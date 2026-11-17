// Counts the frames the game presents, for the video recorder (mtg09_capture.cpp waits for each new one).
//
// D3DDevice_Swap is sub_82565778: the only function of default.xex that calls the kernel's VdSwap (found by searching
// the generated code for __imp__VdSwap, 2026-10-21; Peggle 1's was sub_824430C8, Peggle 2's sub_8261FE50). The hook
// calls the original and counts; it changes no PPC register.
//
// How the wrapping works: each recompiled function sub_XXXXXXXX is a weak alias of __imp__sub_XXXXXXXX. The strong
// definition here wins for every caller (direct, and indirect through the function table), and __imp__ is still the
// original.

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include <mutex>
#include <string>
#include <unordered_map>
#include <rex/system/kernel_state.h>
#include <rex/chrono/clock.h>
#include <rex/cvar.h>
#include <rex/hook.h>
#include <rex/logging.h>
#include <rex/platform.h>

#include "mtg09_touch.h"

#include "mtg09_capture.h"
#include "mtg09_pc_profiler.h"
#if MTG09_NATIVE_RENDERER
#include "me/me_native_system.h"
#endif
#if MTG09_RENUT_RENDERER
#include <thread>

#include "renut_engine/display_sync.h"  // 2026-10-20: banjo_display_sync (PaceRenutSwap)
#include "renut_engine/gpu/banjo_renut_select.h"
#include "renut_engine/gpu/banjo_shared_hooks.h"
#include "me/mtg09_render_mode.h"
#endif

// mtg09_fps = 60 (docs/mtg09-notes.md, "60 frames a second").
//
// The Xbox 360 game presents every second vblank (its Direct3D device's presentation interval is 2), and its frame
// step (the function at 0x82 42F8A8) runs two logic updates of 1/60 s for every frame it draws. Presenting every
// vblank alone would therefore run the game at twice its speed. With the key at 60 the port sets the interval to
// one vblank and the frame step (through tools/fps_updates.py) asks mtg09_fps_updates how many updates the frame
// gets: one for each 1/60 s that passed since the last frame, never fewer than one or more than the game's own two.
// So a frame that took one vblank gets one update, a frame that took two gets two (as on the Xbox 360), and the
// game's speed is the same at 60, at 30 and at anything between; below 30 it slows down as the Xbox 360 game does.
// 2026-10-20 (the user): 60 by default in every build (the deko3d renderer leaves the room); 30 was the default before.
REXCVAR_DEFINE_INT32(mtg09_fps, 0, "Mtg09",
                     "Frames a second the game presents: 60 (every vblank, one logic update per 1/60 s that passed: "
                     "the default) or 30 (the Xbox 360 game: a frame every second vblank, two logic updates per "
                     "frame). The game speed is the same either way");

namespace {

// bejeweled3-nx (2026-10-21): the device word that holds the presentation interval: +13984 in XDK 20764
// (out/renut_port/device_offsets.md: SynchronizeToPresentationInterval, sub_822F59F0, reads it there; the layout is
// Peggle 2's 21256 with two shifts, -24 from 11584 and -16 from 13600, so Peggle 2's +14000 is +13984 here). Peggle 1's
// XDK 7776 had it at +13596, as N&B's 7645.
constexpr uint32_t kDeviceIntervalOffset = 0x3630;  // Magic 2012 (XDK 20500): sub_82565348 lo lee y compara con 0/1/2/4
// mtg09: con el renderer de Renut el device es el suyo (Direct3D_CreateDevice_hook), con la
// distribucion de Bejeweled 3 (+13984); con la GPU emulada es el del XDK de Magic (+0x3630).
uint32_t IntervalOffset();

bool Fps60() {
  static const bool on = REXCVAR_GET(mtg09_fps) >= 60 && kDeviceIntervalOffset != 0;
  return on;
}

}  // namespace

// Called by the game's frame step before its second logic update (tools/fps_updates.py): 2 = run it, 1 = skip it.
// Game thread only.
extern "C" int mtg09_fps_updates(void) {
  if (!Fps60()) return 2;
  using Clock = std::chrono::steady_clock;
  constexpr double kUpdate = 1.0 / 60.0;
  static Clock::time_point last = Clock::now();
  static double owed = 0.0;  // game time not yet run, in seconds
  static bool logged = false;
  if (!logged) {
    logged = true;
    REXLOG_INFO("[fps] mtg09_fps = 60: a frame every vblank, one logic update per 1/60 s that passed");
  }
  const Clock::time_point now = Clock::now();
  owed += std::chrono::duration<double>(now - last).count();
  last = now;
  // The frame has run its first update already. A second one when one and a half updates or more are owed (the
  // frame took two vblanks); what stays owed is kept small either way, so a long pause is not caught up later.
  const int updates = owed >= 1.5 * kUpdate ? 2 : 1;
  owed -= updates * kUpdate;
  if (owed > kUpdate) owed = kUpdate;
  if (owed < -kUpdate) owed = -kUpdate;
  // Every 10 s: the frames and the updates of the window (60 updates a second = the game's speed is held).
  static Clock::time_point window = now;
  static uint32_t frames = 0, ran = 0;
  ++frames;
  ran += uint32_t(updates);
  if (const double seconds = std::chrono::duration<double>(now - window).count(); seconds >= 10.0) {
    REXLOG_INFO("[fps] last {:.1f} s: {:.1f} frames and {:.1f} logic updates a second ({} frames with two updates)",
                seconds, frames / seconds, ran / seconds, ran - frames);
    window = now;
    frames = ran = 0;
  }
  return updates;
}


#if MTG09_RENUT_RENDERER
REXCVAR_DEFINE_BOOL(mtg09_renut_swap_pacing, true, "Mtg09",
                    "Renut's renderer: the Swap waits for the presentation interval the game set (60 Hz vblanks), as "
                    "the console's does; false = frames as fast as they come (timing tests)");

namespace {

// Renut's renderer (mtg09_renderer = "renut") presents without the console's vertical blank, and its Swap does not
// wait for one: the game would run as fast as the host allows (600-1,200 frames a second on the PC with a minimised
// window). The console's Swap waits for the flip, every 'interval' vblanks of 60 Hz (the device word at +14000: the
// game sets 2, mtg09_fps = 60 makes it 1). So this waits for the previous release plus the interval; a frame that is
// already late goes at once (no catching up), as a late flip does.
void PaceRenutSwap(uint32_t interval) {
  using Clock = std::chrono::steady_clock;
  static Clock::time_point previous{};
  if (!REXCVAR_GET(mtg09_renut_swap_pacing) || interval == 0) return;
  const auto frame = std::chrono::nanoseconds(16'666'667LL * std::min<uint32_t>(interval, 4));
  const auto now = Clock::now();
  // 2026-10-20 (banjo-nx's banjo_display_sync, as its frame limiter does it): with the display's refresh known (the
  // Switch, the display's vsync event), the release is a refresh plus the measured phase; a late frame goes at once.
  // Otherwise (the key off, the PC, the refresh not known yet) the timer below.
  banjo::display_sync::Start();
  {
    static uint64_t previous_release = 0;
    const auto to_ns = [](Clock::time_point t) {
      return uint64_t(std::chrono::duration_cast<std::chrono::nanoseconds>(t.time_since_epoch()).count());
    };
    bool anchored = false;
    const uint64_t release = banjo::display_sync::NextRelease(to_ns(now), previous_release, uint64_t(frame.count()),
                                                              &anchored);
    if (release) {
      previous_release = release;
      const Clock::time_point at{std::chrono::duration_cast<Clock::duration>(std::chrono::nanoseconds(release))};
      for (;;) {
        const auto t = Clock::now();
        if (t >= at) break;
        if (at - t > std::chrono::microseconds(400))
          std::this_thread::sleep_for(at - t - std::chrono::microseconds(400));
        else
          std::this_thread::yield();
      }
      banjo::display_sync::NoteRelease(release, anchored);
      previous = std::max(at, now);
      return;
    }
    previous_release = 0;
  }
  const auto due = previous + frame;
  if (previous == Clock::time_point{} || due <= now) {
    previous = now;
    return;
  }
  // The last part is yielded away instead of slept: Windows' sleeps overshoot by up to ~1 ms; Horizon's
  // svcSleepThread is precise, so the console spins only the last 0.4 ms (banjo-nx's frame limiter's tail).
#if REX_PLATFORM_SWITCH
  constexpr auto kTail = std::chrono::microseconds(400);
#else
  constexpr auto kTail = std::chrono::microseconds(1500);
#endif
  for (;;) {
    const auto t = Clock::now();
    if (t >= due) break;
    const auto left = due - t;
    if (left > kTail)
      std::this_thread::sleep_for(left - kTail);
    else
      std::this_thread::yield();
  }
  previous = due;
}

}  // namespace
#endif

namespace {
// T3: no reader right now (the Swap hook only counts); kept for the hook that will pace the 2009 game.
[[maybe_unused]] uint32_t IntervalOffset() {
#if MTG09_RENUT_RENDERER
  if (::banjo::renut_gpu::Active()) return 13984u;
#endif
  return kDeviceIntervalOffset;
}
}  // namespace

// 2009: D3DDevice_Swap is sub_825488F8 - the only function of default.xex that calls the kernel's VdSwap (searched
// the generated code for __imp__VdSwap, 2026-11-09; Magic 2012's is sub_82566DB8, Peggle 2's sub_8261FE50). The hook
// calls the original and counts the frame; it changes no PPC register.
//
// T3: the hook only counts. The presentation interval is NOT read here: the offset the 2012 hook uses (0x3630) is
// Magic 2012's device layout, so reading it in 2009 would read a word of some other field. The count says whether
// the game presents at all; it is logged every 5 s.
// Magic 2009 (2026-11-09): sub_82B81C90 demands a Live sign-in, then says a new version must be downloaded and closes the
// game. It returns at once if Token.file exists. Only that check sees the file as present: a real file would also skip
// mounting Update001 in sub_82B60730.
extern "C" REX_FUNC(__imp__sub_823497E8);
REX_HOOK_RAW(sub_823497E8) {  // does this file exist?
  const bool version_check = ctx.lr == 0x82B81CB8;
  __imp__sub_823497E8(ctx, base);
  if (version_check) ctx.r3.u64 = 1;
}

// Magic 2009 (2026-11-09): the profile display (sub_82B7E6A8) sets the deck name on render states of a button that does
// not have them. Nothing to set on a missing one.
extern "C" REX_FUNC(__imp__sub_822BAAA8);
REX_HOOK_RAW(sub_822BAAA8) {  // set a render state's text
  if (ctx.r3.u32 == 0) {
    return;
  }
  __imp__sub_822BAAA8(ctx, base);
}

// Magic 2009 (2026-11-10): the campaign and challenge screens walk their match list with no check for an empty one.
extern "C" REX_FUNC(__imp__sub_82B76450);
REX_HOOK_RAW(sub_82B76450) {
  const auto be = [base](uint32_t a) {
    const uint8_t* p = base + a;
    return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
  };
  const uint32_t list = ctx.r3.u32;
  if (be(list + 0xA24) == be(list + 0xA28)) {
    ctx.r3.u64 = uint64_t(-1);
    return;
  }
  __imp__sub_82B76450(ctx, base);
}

// Challenge boards (.XYL from the Xbox data.wad) carry raw pointers from the developers' machine (0x80BCE510, 38 times in
// challenge 1) in their undo records. The undo snapshot (sub_82A4FA60 -> sub_82A4F388) writes each record's card id
// through sub_82A4E2C8, which reads +0x15C of the pointer: harmless on the console, unmapped here. A pointer that is not
// readable guest memory is cleared, which the function already handles (it writes -1 for no card).
static bool GuestReadable(uint32_t address, uint32_t size) {
  auto* kernel = rex::system::kernel_state();
  auto* memory = kernel ? kernel->memory() : nullptr;
  auto* heap = memory ? memory->LookupHeap(address) : nullptr;
  return heap && heap->QueryRangeAccess(address, address + size - 1) != rex::memory::PageAccess::kNoAccess;
}
extern "C" REX_FUNC(__imp__sub_82A4E2C8);
REX_HOOK_RAW(sub_82A4E2C8) {
  uint8_t* field = base + ctx.r3.u32;
  const uint32_t card = uint32_t(field[0]) << 24 | uint32_t(field[1]) << 16 | uint32_t(field[2]) << 8 | field[3];
  if (card && !GuestReadable(card + 0x15C, 4)) {
    std::memset(field, 0, 4);
  }
  __imp__sub_82A4E2C8(ctx, base);
}
// The whole list, before a snapshot (sub_82A4FA60, this r3 = 0x82DC767C's object + 0x13D4; records 0x8C bytes from
// +0x80B0 to +0x80B4, the current one at +0x809C; r6 = how many the last snapshot wrote). After a challenge board loads
// the list holds garbage (types like 513 or 0x11409832, dozens of bad pointers each): a fresh game has no history, so a
// list with any type outside 1..0x28 is emptied.
extern "C" REX_FUNC(__imp__sub_82A4FA60);
REX_HOOK_RAW(sub_82A4FA60) {
  const auto be = [base](uint32_t a) {
    const uint8_t* p = base + a;
    return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
  };
  const auto store = [base](uint32_t a, uint32_t v) {
    uint8_t* p = base + a;
    p[0] = uint8_t(v >> 24); p[1] = uint8_t(v >> 16); p[2] = uint8_t(v >> 8); p[3] = uint8_t(v);
  };
  const uint32_t self = ctx.r3.u32;
  const uint32_t begin = be(self + 0x80B0), end = be(self + 0x80B4);
  bool bad = end < begin || (end - begin) % 0x8C != 0 || (end > begin && !GuestReadable(begin, end - begin));
  for (uint32_t r = begin; !bad && r < end; r += 0x8C) {
    const uint32_t type = be(r + 4);
    bad = type == 0 || type > 0x28;
  }
  if (bad) {
    store(self + 0x80B4, begin);
    store(self + 0x809C, begin);
    if (ctx.r6.u32) store(ctx.r6.u32, 0);
  }
  __imp__sub_82A4FA60(ctx, base);
}

// The same records, one at a time (sub_82A4F388, on the snapshot's own copy of a 0x8C-byte record; type at +4, the
// card at +0xC for most types). When that card is not readable the whole record is garbage (its other pointers too,
// e.g. +0x14 of type 10/11 faulted in sub_82A4EC50): its type is cleared so only the time at +8 is written.
extern "C" REX_FUNC(__imp__sub_82A4F388);
REX_HOOK_RAW(sub_82A4F388) {
  uint8_t* record = base + ctx.r3.u32;
  const auto be = [record](uint32_t at) {
    const uint8_t* p = record + at;
    return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
  };
  // Every field reader (sub_82A4E218/E278/E2C8/E318/E368/EC50/ED48/EDA0) writes -1 for a null pointer and otherwise
  // reads +0x58..+0x528 of it. Small values (< 0x10000) are counts or flags and stay.
  const uint32_t type = be(4);
  if (type == 0xC) {
    const uint32_t buffer = be(0x88);  // copied whole (0x804 bytes): drop the record if it is not there
    if (!GuestReadable(buffer, 0x804)) { std::memset(record + 4, 0, 4); }
  } else {
    // Its main card (+0xC) gone: the restore (sub_82A52848) would look up abilities of a null card (sub_82A6FB18
    // faulted on +0x2A4), so the whole record goes.
    const uint32_t card = be(0xC);
    if (card >= 0x10000 && !GuestReadable(card, 4) && type != 0xE && type != 0xF && type != 0x10 && type != 4) {
      std::memset(record + 4, 0, 4);
     
    }
    for (uint32_t at = 0xC; at < 0x8C; at += 4) {
      const uint32_t v = be(at);
      if (v >= 0x10000 && !GuestReadable(v, 4)) { std::memset(record + at, 0, 4); }
    }
  }
  __imp__sub_82A4F388(ctx, base);
}

// Pick a basic land to fill a deck up to 60 cards (sub_82BA3170 / sub_82BA29C0). The five land lists are filled while
// card files load (sub_82A75020), but cards load only for decks whose +0x5C is set: a challenge deck has it clear, so
// the lists were empty and the pick read a null card (challenge crash). Load the pending cards first, as the game does
// for the other decks.
extern "C" REX_FUNC(__imp__sub_82B97748);
extern "C" REX_FUNC(__imp__sub_82A8D568);
REX_HOOK_RAW(sub_82A8D568) {
  const auto be = [base](uint32_t a) {
    const uint8_t* p = base + a;
    return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
  };
  const uint32_t lands = ctx.r3.u32, colour = ctx.r4.u32;
  const auto count = [&] {
    const uint32_t v = lands + (colour + 0x649) * 0x18;
    return (be(v + 0x10) - be(v + 0xC)) / 4;
  };
  if (colour < 5 && count() == 0) {
    // The campaign's pending loads (sub_82B97AC0) start with these three files; a challenge never queues them.
    const uint64_t r1 = ctx.r1.u64, r3 = ctx.r3.u64, r4 = ctx.r4.u64, r5 = ctx.r5.u64, r6 = ctx.r6.u64;
    ctx.r1.u64 = r1 - 0x200;
    const uint32_t name = ctx.r1.u32 + 0x100;
    for (const char* file : {"10e_Land.xml", "ALA_Land.xml", "ZEN_Land.xml"}) {
      std::memcpy(base + name, file, std::strlen(file) + 1);
      ctx.r3.u64 = name;
      __imp__sub_82B97748(ctx, base);
    }
    ctx.r1.u64 = r1; ctx.r3.u64 = r3; ctx.r4.u64 = r4; ctx.r5.u64 = r5; ctx.r6.u64 = r6;
  }
  __imp__sub_82A8D568(ctx, base);
}

// Magic 2009 (2026-11-09): the dialogue code keeps a pointer to a third button, "Dialogue_Third", that DIALOGUE.XML does
// not have, and calls its methods. It gets a stand-in whose methods all do nothing (0x821EA720 is a bare blr).
extern "C" REX_FUNC(__imp__sub_822A9230);
REX_HOOK_RAW(sub_822A9230) {  // find a UI element by name
  const bool third = std::strcmp(reinterpret_cast<const char*>(base + ctx.r3.u32), "Dialogue_Third") == 0;
  __imp__sub_822A9230(ctx, base);
  if (!third || ctx.r3.u32 != 0) return;
  static uint32_t stand_in = 0;
  if (stand_in == 0) {
    const auto put = [base](uint32_t address, uint32_t value) {
      uint8_t* p = base + address;
      p[0] = uint8_t(value >> 24), p[1] = uint8_t(value >> 16), p[2] = uint8_t(value >> 8), p[3] = uint8_t(value);
    };
    stand_in = REX_KERNEL_MEMORY()->SystemHeapAlloc(0x800, 16);
    std::memset(base + stand_in, 0, 0x800);
    const uint32_t vtable = stand_in + 0x400;
    put(stand_in, vtable);
    for (uint32_t i = 0; i < 0x400; i += 4) put(vtable + i, 0x821EA720);
  }
  ctx.r3.u64 = stand_in;
}

// Magic 2009 (2026-11-09): the menu copies the name of the player's avatar with wcscpy; with no avatar in its list the
// source is null. An empty name lets it go on.
extern "C" REX_FUNC(__imp__sub_82919038);
REX_HOOK_RAW(sub_82919038) {  // wcscpy
  if (ctx.r4.u32 == 0) {
    std::memset(base + ctx.r3.u32, 0, 2);
    return;
  }
  __imp__sub_82919038(ctx, base);
}

// Magic 2009 (2026-11-09): the loading screen (sub_82B714F0) asks for \Art_Assets\Loading_Screens\background_NN, which no
// data file has, and crashes on the null texture. The five backgrounds are in Frontend\Common\ui_graphics.
extern "C" REX_FUNC(__imp__sub_8237F598);
REX_HOOK_RAW(sub_8237F598) {  // load texture by name
  if (ctx.lr == 0x82B7170C) {
    char* name = reinterpret_cast<char*>(base + ctx.r3.u32);
    static constexpr char kPrefix[] = "\\Art_Assets\\Loading_Screens\\background_";
    if (std::strncmp(name, kPrefix, sizeof(kPrefix) - 1) == 0) {
      const int n = std::atoi(name + sizeof(kPrefix) - 1);
      const int index = ((n > 0 ? n - 1 : 0) % 5) + 1;
      std::snprintf(name, 112, "\\Frontend\\Common\\ui_graphics\\background_0%d", index);
    }
  }
  __imp__sub_8237F598(ctx, base);
}

// Magic 2009 (2026-11-09): the title update's menu code uses options that DATA.XML does not declare (var_InstantResolution,
// var_API_Thinking_Time, var_API_CPU_Time, var_GO_Shadows), and writes to the missing variable. Each gets a zeroed block.
extern "C" REX_FUNC(__imp__sub_822A7560);
REX_HOOK_RAW(sub_822A7560) {  // find a data variable by name
  const std::string name(reinterpret_cast<const char*>(base + ctx.r3.u32));
  __imp__sub_822A7560(ctx, base);
  if (ctx.r3.u32 != 0) return;
  static std::mutex mutex;
  static std::unordered_map<std::string, uint32_t> blocks;
  std::lock_guard<std::mutex> lock(mutex);
  uint32_t& block = blocks[name];
  if (block == 0) {
    block = REX_KERNEL_MEMORY()->SystemHeapAlloc(64, 16);
    std::memset(base + block, 0, 64);
  }
  ctx.r3.u64 = block;
}

extern "C" REX_FUNC(__imp__sub_825488F8);
REX_HOOK_RAW(sub_825488F8) {  // D3DDevice_Swap
  // The touches since the previous frame, on the game's thread between two frames (mtg09_touch.cpp).
  mtg09::touch::Dispatch(ctx, base);
  uint64_t frames;
#if MTG09_RENUT_RENDERER
  if (::banjo::renut_gpu::Active()) {
    uint8_t interval_bytes[4];
    std::memcpy(interval_bytes, base + ctx.r3.u32 + IntervalOffset(), 4);
    if (!kDeviceIntervalOffset) interval_bytes[3] = 1;
    renut_native_sub_825488F8(ctx, base);  // Renut's Swap (presents)
    // Renut's Swap does not reach the kernel's VdSwap, which advances the SDK's frame clock.
    rex::chrono::Clock::NotifyGuestSwap();
    frames = g_mtg09_game_frames.fetch_add(1, std::memory_order_relaxed) + 1;
    PaceRenutSwap(interval_bytes[3]);
    mtg09::render::OnPresented(frames);  // PC: the docked / handheld test toggles
  } else
#endif
  {
    __imp__sub_825488F8(ctx, base);
    frames = g_mtg09_game_frames.fetch_add(1, std::memory_order_relaxed) + 1;
#if MTG09_NATIVE_RENDERER
    // The native ring thread waits in a WAIT_REG_MEM for the game's frame pacing word most of each frame
    // (docs/mtg09-notes.md): check it again now rather than at the end of masseffect_native_wait_reg_mem_us.
    me::native::SignalGuestProgress();
#endif
  }
  using Clock = std::chrono::steady_clock;
  static Clock::time_point window = Clock::now();
  static uint64_t window_frames = 0;
  const Clock::time_point now = Clock::now();
  if (const double seconds = std::chrono::duration<double>(now - window).count(); seconds >= 5.0) {
    REXLOG_INFO("[swap] {} swaps so far: {} in {:.1f} s ({:.1f} a second)", frames, frames - window_frames, seconds,
                static_cast<double>(frames - window_frames) / seconds);
    window = now;
    window_frames = frames;
  }
}

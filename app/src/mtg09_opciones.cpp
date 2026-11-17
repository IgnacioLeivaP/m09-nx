// See mtg09_opciones.h.

#include "mtg09_opciones.h"

#include <filesystem>
#include <fstream>
#include <map>
#include <mutex>

#include <cstring>

#include <rex/cvar.h>
#include <rex/filesystem.h>
#include <rex/hook.h>
#include <rex/logging.h>

REXCVAR_DECLARE(uint32_t, user_language);  // the SDK's (xam_user.cpp)

namespace mtg09::opciones {
namespace {

std::mutex g_mutex;
bool g_read = false;
std::map<std::string, std::string> g_values;

std::filesystem::path File() { return rex::filesystem::GetExecutableFolder() / "mtg09_opciones.txt"; }

void ReadLocked() {
  if (g_read) return;
  g_read = true;
  std::ifstream in(File());
  std::string line;
  while (std::getline(in, line)) {
    while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
    const size_t eq = line.find('=');
    if (line.empty() || line[0] == '#' || eq == std::string::npos) continue;
    g_values[line.substr(0, eq)] = line.substr(eq + 1);
  }
}

void WriteLocked() {
  std::ofstream out(File(), std::ios::trunc);
  out << "# Opciones de Magic 2009 elegidas en Ayuda y opciones (se aplican al reiniciar el juego)\n";
  for (const auto& [key, value] : g_values) out << key << '=' << value << '\n';
}

bool Allowed(const std::string& key, const std::string& value) {
  // Magic 2009 trae texto en ingles, frances, aleman, espanol e italiano (TEXT_00N.BSF: 001, 004, 005, 006, 007).
  if (key == "idioma") return value == "en" || value == "es" || value == "fr" || value == "de" || value == "it";
  if (key == "estilo") return value == "xbox" || value == "ps" || value == "switch";
  return false;
}

}  // namespace

std::string Get(const std::string& key) {
  std::lock_guard<std::mutex> lock(g_mutex);
  ReadLocked();
  auto it = g_values.find(key);
  return it == g_values.end() ? std::string() : it->second;
}

bool HandleMessage(const std::string& message) {
  static const std::string kPrefix = "mtg09:";
  if (message.compare(0, kPrefix.size(), kPrefix) != 0) return false;
  const std::string body = message.substr(kPrefix.size());
  const size_t eq = body.find('=');
  const std::string key = body.substr(0, eq), value = eq == std::string::npos ? "" : body.substr(eq + 1);
  if (!Allowed(key, value)) {
    REXLOG_WARN("[opciones] unknown message '{}'", message);
    return true;
  }
  std::lock_guard<std::mutex> lock(g_mutex);
  ReadLocked();
  g_values[key] = value;
  WriteLocked();
  REXLOG_INFO("[opciones] {} = {} (saved in {})", key, value, File().string());
  return true;
}

std::string CurrentLanguage() {
  switch (REXCVAR_GET(user_language)) {
    case 2: return "ja";
    case 3: return "de";
    case 4: return "fr";
    case 5: return "es";
    case 6: return "it";
    case 9: return "pt";
    default: return "en";
  }
}

std::string ButtonStyle() {
  const std::string style = Get("estilo");
  return style.empty() ? "xbox" : style;
}

}  // namespace mtg09::opciones

// Magic 2009 (2026-11-10): the channel from the menus to the port. The engine registers the Lua function EmptyFunction
// (sub_82B65630, returns 0 and does nothing); our screens (game/FrontEnd/MTG09_*.XML, tools/opciones09.py) call
// EmptyFunction('mtg09:idioma=es'). The engine's Lua functions get a wrapper in r3 whose +4 is the lua_State
// (sub_82377E00, called by the trampoline sub_8239C3A0); lua_tolstring is sub_8224E858 (as luaB_print sub_8239C468 uses it).
extern "C" REX_FUNC(sub_8224E858);
extern "C" REX_FUNC(__imp__sub_82B65630);
REX_HOOK_RAW(sub_82B65630) {  // EmptyFunction
  const uint8_t* wrapper = base + ctx.r3.u32;
  const uint32_t lua_state = uint32_t(wrapper[4]) << 24 | uint32_t(wrapper[5]) << 16 | uint32_t(wrapper[6]) << 8 | wrapper[7];
  if (lua_state) {
    ctx.r3.u64 = lua_state;
    ctx.r4.s64 = 1;
    ctx.r5.u64 = 0;
    sub_8224E858(ctx, base);  // lua_tolstring(L, 1, NULL): NULL when there is no argument or it is not a string
    if (ctx.r3.u32) {
      const char* text = reinterpret_cast<const char*>(base + ctx.r3.u32);
      mtg09::opciones::HandleMessage(std::string(text, strnlen(text, 128)));
    }
  }
  ctx.r3.u64 = 0;
}

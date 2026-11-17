// GENERADO por tools/workers09.py desde nx/app/generated/default/mtg09_recomp.164.cpp (sub_82A9BA38). No editar a mano.
// Magic 2009 TU 0.0.4.3: los 4 trabajadores de la partida (sub_82A9BA38) giraban al 100% sin tareas. Traduccion original
// copiada sin cambios salvo una pausa del host en sus tres esperas (ver tools/workers09.py). La funcion generada sigue
// disponible como __imp__sub_82A9BA38.
#include "generated/default/mtg09_init.h"

#include <chrono>
#include <thread>
#include <rex/cvar.h>

REXCVAR_DEFINE_INT32(mtg09_worker_idle_us, 100, "Mtg09",
    "Match workers: sleep this many microseconds after 64 polls with no progress; 0 restores busy polling")
    .range(0, 5000);

namespace {
inline void WorkerIdle(uint32_t& polls, int idle_us) {
  if (idle_us > 0 && ++polls >= 64) std::this_thread::sleep_for(std::chrono::microseconds(idle_us));
}
}  // namespace

extern "C" REX_FUNC(sub_82A9BA38) {
	REX_FUNC_PROLOGUE();
	uint32_t idle_polls = 0;
	const int idle_us = REXCVAR_GET(mtg09_worker_idle_us);
	PPCRegister ctr{};
	PPCXERRegister xer{};
	PPCCRRegister cr6{};
	PPCRegister r25{};
	PPCRegister r26{};
	PPCRegister r27{};
	PPCRegister r28{};
	PPCRegister r29{};
	PPCRegister r30{};
	PPCRegister r31{};
	uint32_t ea{};
	ctx.r12.u64 = ctx.lr;
	ctx.lr = 0x82A9BA40;
	ea = -144 + ctx.r1.u32;
	REX_STORE_U32(ea, ctx.r1.u32);
	ctx.r1.u32 = ea;
	ctx.r11.u64 = REX_LOAD_D_U32(ctx.r3.u32, 64);
	r30.u64 = ctx.r3.u64;
	cr6.compare<int32_t>(ctx.r11.s32, 0, xer);
	if (!cr6.eq) goto loc_82A9BCB8;
	r25.s64 = 0;
	r29.s64 = 1;
	r31.s64 = -2099511296;
	r27.s64 = 2;
loc_82A9BA64:
	ctx.r11.u64 = REX_LOAD_D_U32(r30.u32, 48);
	cr6.compare<int32_t>(ctx.r11.s32, 0, xer);
	if (!cr6.eq) goto loc_82A9BA8C;
	ctx.r3.u64 = REX_LOAD_D_U32(r31.u32, 30332);
	ctx.lr = 0x82A9BA78;
	sub_82A83038(ctx, base);
loc_82A9BA78:
	ctx.r11.u64 = REX_LOAD_D_U32(ctx.r3.u32, 24);
	cr6.compare<uint32_t>(ctx.r11.u32, 0, xer);
	if (cr6.eq) { WorkerIdle(idle_polls, idle_us); goto loc_82A9BA78; }
	ctx.r3.u64 = REX_LOAD_D_U32(ctx.r3.u32, 24);
	ctx.lr = 0x82A9BA8C;
	sub_82AA1F78(ctx, base);
loc_82A9BA8C:
	ctx.r11.u64 = REX_LOAD_D_U32(r30.u32, 56);
	cr6.compare<int32_t>(ctx.r11.s32, 0, xer);
	if (cr6.eq) goto loc_82A9BAA0;
	REX_STORE_D_U32(r30.u32, 56, r25.u32);
	REX_STORE_D_U32(r30.u32, 52, r25.u32);
loc_82A9BAA0:
	r26.u64 = r25.u64;
loc_82A9BAA4:
	r28.u64 = REX_LOAD_D_U32(r30.u32, 52);
	ctx.r11.u64 = REX_LOAD_D_U32(r30.u32, 52);
	cr6.compare<uint32_t>(ctx.r11.u32, 9, xer);
	if (cr6.gt) goto loc_82A9BC8C;
	ctx.r12.s64 = -2102788096;
	ctx.r0.u64 = ((uint32_t)(ctx.r11.u32 << 2));
	ctx.r12.s64 = ctx.r12.s64 + -17716;
	ctx.r0.u64 = REX_LOAD_U32(ctx.r12.u32 + ctx.r0.u32);
	ctr.u64 = ctx.r0.u64;
	switch (ctx.r11.u32) {
	case 0:
		goto loc_82A9BAF4;
	case 1:
		goto loc_82A9BB48;
	case 2:
		goto loc_82A9BC8C;
	case 3:
		goto loc_82A9BC20;
	case 4:
		goto loc_82A9BC34;
	case 5:
		goto loc_82A9BC48;
	case 6:
		goto loc_82A9BC50;
	case 7:
		goto loc_82A9BC64;
	case 8:
		goto loc_82A9BC78;
	case 9:
		goto loc_82A9BC80;
	default:
		__builtin_trap(); // Switch case out of range
	}
loc_82A9BAF4:
	ctx.r11.u64 = REX_LOAD_D_U32(r30.u32, 0);
	cr6.compare<int32_t>(ctx.r11.s32, 0, xer);
	if (!cr6.eq) { WorkerIdle(idle_polls, idle_us); goto loc_82A9BAA4; }
	ctx.r3.u64 = REX_LOAD_D_U32(r31.u32, 30332);
	ctx.lr = 0x82A9BB08;
	sub_82A83038(ctx, base);
	ctx.r3.s64 = ctx.r3.s64 + 28;
	ctx.lr = 0x82A9BB10;
	__imp__RtlEnterCriticalSection(ctx, base);
	ctx.r3.u64 = REX_LOAD_D_U32(r31.u32, 30332);
	ctx.lr = 0x82A9BB18;
	sub_82A83038(ctx, base);
	ctx.r11.u64 = ctx.r3.u64;
	ctx.r10.u64 = REX_LOAD_D_U32(r30.u32, 48);
	ctx.r3.u64 = REX_LOAD_D_U32(r31.u32, 30332);
	ctx.r9.u64 = ctx.r10.u8 & 0x20 ? 0 : (r29.u32 << (ctx.r10.u8 & 0x3F));
	ctx.r8.u64 = REX_LOAD_D_U32(ctx.r11.u32, 20);
	ctx.r7.u64 = ctx.r9.u64 | ctx.r8.u64;
	REX_STORE_D_U32(ctx.r11.u32, 20, ctx.r7.u32);
	REX_STORE_D_U32(r30.u32, 52, r29.u32);
	ctx.lr = 0x82A9BB3C;
	sub_82A83038(ctx, base);
	ctx.r3.s64 = ctx.r3.s64 + 28;
	ctx.lr = 0x82A9BB44;
	__imp__RtlLeaveCriticalSection(ctx, base);
	goto loc_82A9BC8C;
loc_82A9BB48:
	ctx.r3.u64 = REX_LOAD_D_U32(r31.u32, 30332);
	ctx.lr = 0x82A9BB50;
	sub_82A83038(ctx, base);
	ctx.r3.s64 = ctx.r3.s64 + 28;
	ctx.lr = 0x82A9BB58;
	__imp__RtlEnterCriticalSection(ctx, base);
	ctx.r3.u64 = REX_LOAD_D_U32(r31.u32, 30332);
	ctx.lr = 0x82A9BB60;
	sub_82A83038(ctx, base);
	ctx.r11.u64 = REX_LOAD_D_U32(ctx.r3.u32, 16);
	ctx.r3.u64 = REX_LOAD_D_U32(r31.u32, 30332);
	cr6.compare<int32_t>(ctx.r11.s32, 0, xer);
	if (!cr6.eq) goto loc_82A9BBA0;
	ctx.lr = 0x82A9BB74;
	sub_82A83038(ctx, base);
	ctx.r11.u64 = ctx.r3.u64;
	ctx.r10.u64 = REX_LOAD_D_U32(r30.u32, 48);
	ctx.r3.u64 = REX_LOAD_D_U32(r31.u32, 30332);
	ctx.r9.u64 = ctx.r10.u8 & 0x20 ? 0 : (r29.u32 << (ctx.r10.u8 & 0x3F));
	ctx.r8.u64 = REX_LOAD_D_U32(ctx.r11.u32, 20);
	// andc r7,r8,r9
	ctx.r7.u64 = ctx.r8.u64 & ~ctx.r9.u64;
	REX_STORE_D_U32(ctx.r11.u32, 20, ctx.r7.u32);
	ctx.lr = 0x82A9BB94;
	sub_82A83038(ctx, base);
	ctx.r3.s64 = ctx.r3.s64 + 28;
	ctx.lr = 0x82A9BB9C;
	__imp__RtlLeaveCriticalSection(ctx, base);
	goto loc_82A9BC8C;
loc_82A9BBA0:
	ctx.lr = 0x82A9BBA4;
	sub_82A83038(ctx, base);
	ctx.r3.s64 = ctx.r3.s64 + 28;
	ctx.lr = 0x82A9BBAC;
	__imp__RtlLeaveCriticalSection(ctx, base);
	ctx.r3.u64 = r30.u64;
	ctx.lr = 0x82A9BBB4;
	sub_82A9B5D8(ctx, base);
	cr6.compare<int32_t>(ctx.r3.s32, 0, xer);
	ctx.r3.u64 = REX_LOAD_D_U32(r31.u32, 30332);
	if (!cr6.eq) goto loc_82A9BBDC;
	ctx.lr = 0x82A9BBC4;
	sub_82A83038(ctx, base);
	ctx.r11.u64 = REX_LOAD_D_U32(r30.u32, 48);
	ctx.r9.u64 = REX_LOAD_D_U32(ctx.r3.u32, 20);
	ctx.r10.u64 = ctx.r11.u8 & 0x20 ? 0 : (r29.u32 << (ctx.r11.u8 & 0x3F));
	// andc r8,r9,r10
	ctx.r8.u64 = ctx.r9.u64 & ~ctx.r10.u64;
	REX_STORE_D_U32(ctx.r3.u32, 20, ctx.r8.u32);
	goto loc_82A9BC8C;
loc_82A9BBDC:
	ctx.lr = 0x82A9BBE0;
	sub_82A83038(ctx, base);
	ctx.r3.s64 = ctx.r3.s64 + 28;
	ctx.lr = 0x82A9BBE8;
	__imp__RtlEnterCriticalSection(ctx, base);
	ctx.r3.u64 = REX_LOAD_D_U32(r31.u32, 30332);
	ctx.lr = 0x82A9BBF0;
	sub_82A83038(ctx, base);
	ctx.r11.u64 = ctx.r3.u64;
	ctx.r10.u64 = REX_LOAD_D_U32(r30.u32, 48);
	ctx.r3.u64 = REX_LOAD_D_U32(r31.u32, 30332);
	ctx.r9.u64 = ctx.r10.u8 & 0x20 ? 0 : (r29.u32 << (ctx.r10.u8 & 0x3F));
	ctx.r8.u64 = REX_LOAD_D_U32(ctx.r11.u32, 20);
	// andc r7,r8,r9
	ctx.r7.u64 = ctx.r8.u64 & ~ctx.r9.u64;
	REX_STORE_D_U32(ctx.r11.u32, 20, ctx.r7.u32);
	ctx.lr = 0x82A9BC10;
	sub_82A83038(ctx, base);
	ctx.r3.s64 = ctx.r3.s64 + 28;
	ctx.lr = 0x82A9BC18;
	__imp__RtlLeaveCriticalSection(ctx, base);
	REX_STORE_D_U32(r30.u32, 52, r27.u32);
	goto loc_82A9BC8C;
loc_82A9BC20:
	ctx.r5.s64 = 0;
	ctx.r4.s64 = 0;
	ctx.r3.u64 = r30.u64;
	ctx.lr = 0x82A9BC30;
	sub_82A9B180(ctx, base);
	goto loc_82A9BC8C;
loc_82A9BC34:
	ctx.r5.s64 = 2;
	ctx.r4.s64 = 0;
	ctx.r3.u64 = r30.u64;
	ctx.lr = 0x82A9BC44;
	sub_82A9B180(ctx, base);
	goto loc_82A9BC8C;
loc_82A9BC48:
	ctx.r4.s64 = 0;
	goto loc_82A9BC84;
loc_82A9BC50:
	ctx.r5.s64 = 0;
	ctx.r4.s64 = 1;
	ctx.r3.u64 = r30.u64;
	ctx.lr = 0x82A9BC60;
	sub_82A9B180(ctx, base);
	goto loc_82A9BC8C;
loc_82A9BC64:
	ctx.r5.s64 = 2;
	ctx.r4.s64 = 2;
	ctx.r3.u64 = r30.u64;
	ctx.lr = 0x82A9BC74;
	sub_82A9B180(ctx, base);
	goto loc_82A9BC8C;
loc_82A9BC78:
	ctx.r4.s64 = 1;
	goto loc_82A9BC84;
loc_82A9BC80:
	ctx.r4.s64 = 2;
loc_82A9BC84:
	ctx.r3.u64 = r30.u64;
	ctx.lr = 0x82A9BC8C;
	sub_82A9B770(ctx, base);
loc_82A9BC8C:
	ctx.r11.u64 = REX_LOAD_D_U32(r30.u32, 52);
	cr6.compare<int32_t>(ctx.r11.s32, r28.s32, xer);
	if (cr6.eq) goto loc_82A9BCAC;
	cr6.compare<int32_t>(r26.s32, 5, xer);
	if (cr6.gt) goto loc_82A9BCAC;
	r26.s64 = r26.s64 + 1;
	ctx.lr = 0x82A9BCA8;
	sub_82A98CB8(ctx, base);
	goto loc_82A9BAA4;
loc_82A9BCAC:
	ctx.r11.u64 = REX_LOAD_D_U32(r30.u32, 64);
	cr6.compare<int32_t>(ctx.r11.s32, 0, xer);
	if (cr6.eq) {
		if (REX_LOAD_D_U32(r30.u32, 52) == r28.u32) WorkerIdle(idle_polls, idle_us);
		else idle_polls = 0;
		goto loc_82A9BA64;
	}
loc_82A9BCB8:
	ctx.r1.s64 = ctx.r1.s64 + 144;
	return;
}

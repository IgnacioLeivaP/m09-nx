// Funciones reescritas a mano: ganan sobre las generadas (que son simbolos debiles).
//
// Caso comun: el compilador de Xbox fusiono la salida "li r3,N; blr" de una funcion
// vecina, y ReXGlue no admite saltar dentro de otra funcion. El codigo original esta
// en el comentario de cada una (tools/xexdump.py dis work/default.img ...).

#include "generated/default/mtg09_init.h"

// 82359CB0  lee la palabra global de 0x82CD9B08 ; si es 0 salta a 0x82359CA8 (r3 a 0 y retorno) ; si no
//           pasa el valor al contador y salta por el
extern "C" REX_FUNC(sub_82359A78) {
  ctx.r11.u64 = 0x82CE0000u;
  ctx.r10.u64 = REX_LOAD_U32(0x82CD9B08u);
  ctx.cr6.compare<uint32_t>(ctx.r10.u32, 0, ctx.xer);
  if (ctx.cr6.eq) {
    ctx.r3.u64 = 0;
    return;
  }
  ctx.r11.u64 = ctx.r10.u32;
  ctx.ctr.u64 = ctx.r11.u64;
  REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);
}

// 824525DC  r11 = *(r3+8); mientras r11: si *(u16*)r11 == 3 -> 0x824525D4 (li r3,0 ; blr)
//           r11 = *(r11+8).  Al terminar: li r3,1 ; blr
extern "C" REX_FUNC(sub_824524B4) {
  ctx.r11.u64 = REX_LOAD_U32(ctx.r3.u32 + 8);
  while (ctx.r11.u32 != 0) {
    ctx.r10.u64 = REX_LOAD_U16(ctx.r11.u32 + 0);
    if (ctx.r10.u32 == 3) {
      ctx.cr6.compare<uint32_t>(ctx.r10.u32, 3, ctx.xer);
      ctx.r3.u64 = 0;
      return;
    }
    ctx.r11.u64 = REX_LOAD_U32(ctx.r11.u32 + 8);
  }
  ctx.cr6.compare<uint32_t>(ctx.r11.u32, 0, ctx.xer);
  ctx.r3.u64 = 1;
}

// Salidas compartidas del Title Update #3 (overrides.toml: "0x82367858" y "0x8244F3BC" son el "li r3,0 ; blr"
// que comparten con la funcion siguiente). El codegen las declara como funcion propia y la continuacion las
// llama con `sub_XXXXXXXX(ctx, base); return;`, que no es lo que hacia el codigo original: ahi era un salto
// dentro de la misma funcion. Se reescriben aqui enteras, como las del 2012 en port/src/fixes.cpp.
//
// 82367848  lis r11,0x82CC ; lbz r10,0x22A0(r11) ; cmplwi cr6,r10,2 ; beq 0x82367860
// 82367858  li r3,0 / blr                       <- salida compartida (declarada en overrides.toml)
// 82367860  lee la palabra global de 0x82CC22F0 ; mientras no sea 0 la mete en el contador y salta por el,
//           si es 0 cae en la salida compartida 0x82367858 (r3 a 0 y retorno)
extern "C" REX_FUNC(sub_82367860) {
  ctx.r11.u64 = 0x82CC0000u;
  ctx.r10.u64 = REX_LOAD_U32(0x82CC22F0u);
  ctx.cr6.compare<uint32_t>(ctx.r10.u32, 0, ctx.xer);
  if (ctx.cr6.eq) {
    ctx.r3.u64 = 0;
    return;
  }
  ctx.r11.u64 = ctx.r10.u32;
  ctx.ctr.u64 = ctx.r11.u64;
  REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);
}

// 8244F3B0  lwz r11,4(r3) ; cmplwi cr6,r11,0 ; beq 0x8244F3C4
// 8244F3BC  li r3,0 / blr                       <- salida compartida (declarada en overrides.toml)
// 8244F3C4  lwz r11,8(r3) ; cmplwi cr6,r11,0 ; beq 0x8244F3E8
// 8244F3D0  lee el entero corto de 0(r11) ; si vale 3 salta a 0x8244F3BC (salida compartida) ; si no avanza
//           al siguiente nodo y repite mientras no sea nulo
// 8244F3E8  li r3,1 / blr
extern "C" REX_FUNC(sub_8244F3C4) {
  ctx.r11.u64 = REX_LOAD_U32(ctx.r3.u32 + 8);
  while (ctx.r11.u32 != 0) {
    ctx.r10.u64 = REX_LOAD_U16(ctx.r11.u32 + 0);
    if (ctx.r10.u32 == 3) {
      ctx.cr6.compare<uint32_t>(ctx.r10.u32, 3, ctx.xer);
      ctx.r3.u64 = 0;
      return;
    }
    ctx.r11.u64 = REX_LOAD_U32(ctx.r11.u32 + 8);
  }
  ctx.cr6.compare<uint32_t>(ctx.r11.u32, 0, ctx.xer);
  ctx.r3.u64 = 1;
}

// Magic 2012 no tiene (aun) copias nativas de funciones calientes: src/cpu/mtg09_hot_guest.cpp
// (las de Bejeweled 3) no se compila, y su configuracion no tiene nada que hacer.
namespace mtg09::hot {
void ConfigureDispatch(bool) {}
}  // namespace mtg09::hot

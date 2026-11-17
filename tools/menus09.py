#!/usr/bin/env python3
"""The six Magic 2009 XML screens the port changes, generated from the player's WADs.

Magic 2009 does not use Lua: the interface is XML screens inside data.wad. The Title Update executable expects
things the Xbox XML does not have (buttons, variables, textures, a progress screen with a parameter), and the port
hides the Xbox Live rows and puts Language and Button icons into Help and options. This module does those
operations over the original XML: nothing here is game material, only the operations.

    py -3 tools/menus09.py --game <folder with data.wad> --pc <folder with Data_Core.wad> --out <FrontEnd folder>

Output: BACKGROUND3D.XML, CAMPAIGN_PROGRESS_SOLO.XML, DATA.XML, HELP_AND_OPTIONS.XML, MAINMENU.XML and
SINGLEPLAYER.XML. The installer leaves them in <game_root>/FrontEnd/ (the game loads that folder before the WAD).

`textos(fs, original)` prepares the MTG09_TEXT string tables (Language and Button icons) that tools/update_wad09.py
puts into the Update001.wad.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bsf09  # noqa: E402
import wad12  # noqa: E402

BASE = 'DATA/FRONTEND/'
IDIOMAS = ('en', 'fr', 'de', 'es', 'it')

# Textos de las opciones nuevas en los cinco idiomas del juego (son nuestros, no del juego).
TEXTOS = {
    'MTG09_IDIOMA': ('Language', 'Langue', 'Sprache', 'Idioma', 'Lingua'),
    'MTG09_BOTONES': ('Button icons', 'Icônes des boutons', 'Tastensymbole', 'Iconos de botones', 'Icone dei pulsanti'),
    'MTG09_TT_IDIOMA': ('Choose the language of the game.', 'Choisissez la langue du jeu.',
                        'Wähle die Sprache des Spiels.', 'Elige el idioma del juego.', 'Scegli la lingua del gioco.'),
    'MTG09_TT_BOTONES': ('Choose the style of the button icons.', 'Choisissez le style des icônes des boutons.',
                         'Wähle den Stil der Tastensymbole.', 'Elige el estilo de los iconos de botones.',
                         'Scegli lo stile delle icone dei pulsanti.'),
    'MTG09_REINICIO': ('The change takes effect when you restart the game.',
                       'Le changement prendra effet au redémarrage du jeu.',
                       'Die Änderung wird beim nächsten Spielstart wirksam.',
                       'El cambio se aplicará al reiniciar el juego.',
                       'La modifica avrà effetto al riavvio del gioco.'),
}
NOMBRES = {  # cada opcion con su propio nombre, igual en todos los idiomas
    'MTG09_LANG_EN': 'English', 'MTG09_LANG_FR': 'Français', 'MTG09_LANG_DE': 'Deutsch', 'MTG09_LANG_ES': 'Español',
    'MTG09_LANG_IT': 'Italiano', 'MTG09_ESTILO_XBOX': 'Xbox', 'MTG09_ESTILO_PS': 'PlayStation',
    'MTG09_ESTILO_SWITCH': 'Nintendo Switch',
}
CARPETA_TEXTO = 'UPDATE001/DATA_ALL_PLATFORMS/DATA_REQUIRED/TEXT_PERMANENT/'

# Variables que el ejecutable del Title Update busca en DATA.XML y que el XML de Xbox no declara. Cada linea se
# copia del DATA.XML de la version de PC del jugador (mismo texto, con la sangria de esta pantalla): asi el
# repositorio no lleva ni una linea del juego y el resultado es el del fichero probado en consola.
VARIABLES = (
    'Var_ControllerOne', 'Var_ControllerTwo', 'Var_QuickMatch_SortBy', 'Var_PlayerTwo_Avatar',
    'var_InstantResolution', 'var_API_Thinking_Time', 'var_API_CPU_Time', 'var_LOD', 'var_VSync', 'Var_LOD_Texture',
    'Var_LOD_Geometry', 'Var_LOD_Effects', 'Var_LOD_Dynamic_Lighting', 'var_GO_Shadows', 'var_GO_AntiAliasing',
    'var_GO_ShadowQuality', 'Var_Profile_Input', 'var_Profile_Difficulty', 'Var_CA_Match', 'Var_AchievementToClear',
    'Art_Credit', 'texture_mouse_glow',
)

# Boton que el ejecutable del TU busca en la pantalla background3D (los 9 elementos del segundo jugador: al ultimo
# le escribe un campo de guiButton). En el XML de Xbox el Deck_Backing es uno solo y ancho; el de PC esta partido.
BOTON_DECK = '''
    <guiButton dataName="Deck_Backing_Second">
      <rendCBase>
        <rendText dataRef="MainFont"  string="" flags="ALIGN_CENTRE" scale="0.8165">
          <gStyleApply dataRef="BZ_Normal"/>
        </rendText>
      </rendCBase>
      <gPosition x="0" y="-152"/>
      <gScale/>
      <gAttach anchor="ANCHOR_BOTTOM" refAnchor="ANCHOR_CENTRE"/>
    </guiButton>
'''

# Filas del menu principal que no existen en el port (Xbox Live, logros, tienda y Mentor).
OCULTAS = ('MULTIPLAYER', 'LEADERBOARDS', 'ACHIEVEMENTS', 'DOWNLOADCONTENT', 'MENTOR')


class ErrorMenus(Exception):
    pass


# ------------------------------------------------------------------ background3D

def background3d(xml):
    """El guiButton Deck_Backing_Second, detras del Deck_Backing."""
    if 'Deck_Backing_Second' in xml:
        return xml
    i = xml.index('<guiWidget dataName="Deck_Backing">')
    fin = xml.index('</guiWidget>', i) + len('</guiWidget>')
    nl = '\r\n' if '\r\n' in xml else '\n'
    return xml[:fin] + nl + BOTON_DECK.replace('\n', nl) + xml[fin:]


# ------------------------------------------------------------------ campana

def campana(xml):
    """La pantalla de progreso de campana recibe la lista de partidas (el ejecutable del TU la pide con parametro)."""
    viejo = 'onShowCampaignProgressSolo();'
    if viejo not in xml:
        if 'onShowCampaignProgressSolo(CAMPAIGN_MATCHLIST);' in xml:
            return xml
        raise ErrorMenus('CAMPAIGN_PROGRESS_SOLO.XML: no esta onShowCampaignProgressSolo();')
    return xml.replace(viejo, 'onShowCampaignProgressSolo(CAMPAIGN_MATCHLIST);', 1)


# ------------------------------------------------------------------ DATA.XML

def data(xml, pc_xml):
    """Declara en DATA.XML las variables y texturas que el ejecutable del TU busca y el XML de Xbox no tiene."""
    if 'Var_ControllerOne' in xml:
        return xml
    lineas_pc = {}
    for linea in pc_xml.split('\r\n'):
        m = re.search(r'dataName="([^"]+)"', linea, re.I)
        if m:
            lineas_pc.setdefault(m.group(1).lower(), linea)
    nuevas = []
    for nombre in VARIABLES:
        linea = lineas_pc.get(nombre.lower())
        if linea is None:
            raise ErrorMenus('DATA.XML: el DATA.XML de la version de PC no declara %s' % nombre)
        nuevas.append(linea.lstrip(' '))
    nl = '\r\n' if '\r\n' in xml else '\n'
    fin = xml.rindex('\t</guiScreen>')
    # El tabulador que ya tenia la linea de cierre hace de sangria extra de la primera.
    bloque = '\t' + ''.join('    ' + n + nl for n in nuevas) + '</guiScreen>'
    return xml[:fin] + bloque + xml[fin + len('\t</guiScreen>'):]


# ------------------------------------------------------------------ Ayuda y opciones

def boton(nombre, y, tab, etiqueta, ayuda, codigo):
    """Un renglon como los de Ayuda y opciones."""
    return '''
    <guiButton dataName="{n}">
      <gPosition x="-460" y="{y}"/>
      <tabIndex x="1" y="{t}"/>
      <rendCBase>
        <rendText dataRef="MainFont"  flags="ALIGN_LEFT" scale="0.8165">
          <glsLoadString tag="{e}"/>
          <gStyleApply dataRef="BZ_Normal"/>
        </rendText>
        <rendText cbEvent="CB_WIDGET_HIGHLIGHT" dataRef="MainFont" flags="ALIGN_LEFT" scale="0.8165">
          <glsLoadString tag="{e}"/>
          <gStyleApply dataRef="BZ_Highlight"/>
        </rendText>
      </rendCBase>
      <gScale/>
      <gAttach anchor="ANCHOR_CENTRE" refAnchor="ANCHOR_LEFT"/>
      <gttAddTooltip tooltip="{a}"/>
      <dataMutList dataName="{n}_select">
        <mutCallMutList dataRef="sound_on_select" targetRef="{n}"/>
{c}
      </dataMutList>
      <onEvent cbEvent="CB_WIDGET_HIGHLIGHT" callMutList="sound_on_focus"/>
      <onEvent cbEvent="CB_SELECT" callMutList="{n}_select"/>
      <guiButton dataName="Btn_Achi_BG">
        <gPosition x="460" y="0"/>
        <gMoveToBack/>
        <rendCBase>
          <rendQuadBorder dataRef="backgroundHighlight" width="1000" height="70"
                 textureLeft="20" textureTop="30" textureRight="20" textureBottom="30"
                 displayLeft="20" displayTop="30" displayRight="20" displayBottom="30"
                 fillMiddle="true"  cbEvent="CB_WIDGET_HIGHLIGHT" />
          <rendQuadBorder dataRef="backgroundNormal" width="1000" height="70"
                 textureLeft="20" textureTop="30" textureRight="20" textureBottom="30"
                 displayLeft="20" displayTop="30" displayRight="20" displayBottom="30"
                 fillMiddle="true"  cbEvent="CB_NORMAL" />
        </rendCBase>
        <gHitbox width="768" height="40"/>
        <gScale/>
        <gAttachBackground anchor="ANCHOR_CENTRE" refAnchor="ANCHOR_CENTRE"/>
      </guiButton>
    </guiButton>
'''.format(n=nombre, y=y, t=tab, e=etiqueta, a=ayuda, c=codigo)


def ir_a(pantalla):
    return ('        <mutSetVisible targetRef="HelpAndOptions" visible="false"/>\n'
            '        <mutSetVisible targetRef="%s" visible="true"/>' % pantalla)


def pantalla(nombre, titulo, opciones):
    """Una pantalla con una lista de opciones; cada una manda su mensaje al port y vuelve a Ayuda y opciones."""
    filas = ''
    for i, (etiqueta, mensaje) in enumerate(opciones):
        codigo = ('        <mutLuaCode code="EmptyFunction(\'%s\')"/>\n'
                  '        <mutSetVisible targetRef="%s" visible="false"/>\n'
                  '        <mutSetVisible targetRef="HelpAndOptions" visible="true"/>' % (mensaje, nombre))
        filas += boton('%s_%d' % (nombre, i), -150 + 50 * i, i + 1, etiqueta, 'MTG09_REINICIO', codigo)
    return '''<ggImport>
  <guiScreen dataName="{n}">
    <mutCallCBRecurring dataRef="Rotate_Background"/>

    <dataMutList dataName="{n}_BackCommand">
      <mutLuaCode code="buttonBackSound()"/>
      <mutSetVisible targetRef="{n}" visible="false"/>
      <mutSetVisible targetRef="HelpAndOptions" visible="true"/>
    </dataMutList>
    <mutBind dataRef="{n}_BackCommand" keyId="GUI_BACK"/>

    <gStyleApply dataref ="EnclosingBars_Style" />
    <gStyleApply dataref ="Diamond_Style"/>
    <gStyleApply dataref ="Tooltip_Style"/>

    <guiWidget dataName ="TopBarOverlay">
      <gPosition x="100" y="114"/>
      <rendCBase>
        <rendText dataRef="TitleFont" flags="ALIGN_LEFT_SCALE_TO_FIT"  maxwidth="750" cbEvent="CB_NORMAL" scale="1.0">
          <glsLoadString tag="{t}"/>
          <gStyleApply dataRef="BZ_Menu_Title"/>
        </rendText>
      </rendCBase>
      <gScale/>
      <gAttach anchor="ANCHOR_TOPLEFT" refAnchor="ANCHOR_TOPLEFT"/>
    </guiWidget>
{f}
    <!-- El aviso de reinicio es la ayuda de cada opcion (linea inferior). Barra de botones: solo A y B. -->
    <onShow code="
            lockInput();
            defaultDiamondSetings();
            cDiamond:setX(false);
            cDiamond:setY(false);
            "/>
  </guiScreen>
</ggImport>
'''.format(n=nombre, t=titulo, f=filas)


def sin_envoltura(xml):
    """Solo el <guiScreen> de una pantalla generada (sin <ggImport>)."""
    return xml[xml.index('  <guiScreen'):xml.rindex('</ggImport>')]


def help_and_options(original):
    """HELP_AND_OPTIONS.XML con Idioma en lugar de Mi codigo, una entrada Iconos de botones y sus dos pantallas.

    La lista de pantallas que carga el juego esta fija en el ejecutable: un archivo nuevo no se lee, asi que las dos
    pantallas van dentro de HELP_AND_OPTIONS.XML, detras de la original."""
    t = original.replace('\r\n', '\n')
    ini = t.index('    <!-- Code Screen -->')
    fin = t.index('    <!-- QUIT -->')
    nuevo = ('    <!-- mtg09: Idioma (en lugar de Mi codigo, que no hacia nada) e Iconos de botones -->'
             + boton('help_and_options_mtg09idioma', 100, 6, 'MTG09_IDIOMA', 'MTG09_TT_IDIOMA', ir_a('Mtg09Idioma'))
             + boton('help_and_options_mtg09botones', 150, 7, 'MTG09_BOTONES', 'MTG09_TT_BOTONES',
                     ir_a('Mtg09Botones')) + '\n')
    t = t[:ini] + nuevo + t[fin:]
    quit_ini = t.index('<guiButton dataName="help_and_options_mainmenu">')
    t = t[:quit_ini] + t[quit_ini:].replace('<tabIndex x="1" y="7"/>', '<tabIndex x="1" y="8"/>', 1)
    t, n = re.subn(r'\n\s*hideTrialOnly\(HELP_AND_OPTIONS_REITERATEMYCODE\);', '', t)
    if n != 1:
        raise ErrorMenus('HELP_AND_OPTIONS.XML: no esta hideTrialOnly(...REITERATEMYCODE);')
    t = t.replace('\r\n', '\n')
    idioma = pantalla('Mtg09Idioma', 'MTG09_IDIOMA', [
        ('MTG09_LANG_EN', 'mtg09:idioma=en'), ('MTG09_LANG_FR', 'mtg09:idioma=fr'),
        ('MTG09_LANG_DE', 'mtg09:idioma=de'), ('MTG09_LANG_ES', 'mtg09:idioma=es'),
        ('MTG09_LANG_IT', 'mtg09:idioma=it')])
    botones = pantalla('Mtg09Botones', 'MTG09_BOTONES', [
        ('MTG09_ESTILO_XBOX', 'mtg09:estilo=xbox'), ('MTG09_ESTILO_PS', 'mtg09:estilo=ps'),
        ('MTG09_ESTILO_SWITCH', 'mtg09:estilo=switch')])
    fin = t.rindex('</ggImport>')
    return t[:fin] + sin_envoltura(idioma) + sin_envoltura(botones) + t[fin:]


# ------------------------------------------------------------------ menu principal

def subir(xml, boton_nombre, y_nuevo):
    """Pone en y_nuevo la primera gPosition x="-460" del boton."""
    aguja = '<guiButton dataName="%s">' % boton_nombre
    i = xml.index(aguja)
    m = re.compile(r'<gPosition x="-460" y="-?\d+"/>').search(xml, i)
    if not m:
        raise ErrorMenus('MAINMENU.XML: %s no tiene gPosition x="-460"' % boton_nombre)
    return xml[:m.start()] + '<gPosition x="-460" y="%d"/>' % y_nuevo + xml[m.end():]


def mainmenu(xml):
    """Menu principal sin las filas de Xbox Live y sin la llamada SetPlayer1() del ejecutable."""
    if 'MAINMENU_MULTIPLAYER:setVisible(0);' in xml:
        return xml
    for boton_nombre, y in (('MainMenu_OfflineModes', -100), ('MainMenu_Mentor', -50),
                            ('mainmenu_HelpAndOptions', -50), ('QUITGAMEBUTTON', 0)):
        xml = subir(xml, boton_nombre, y)
    # SetPlayer1() del gui_scripts del juego no existe en el port: la linea se queda en blanco (no se borra, para
    # que el resto de la pantalla no se mueva ni un byte).
    xml, n = re.subn(r'(?m)^[ \t]*SetPlayer1\(\)[ \t]*(?=\r?$)', ' ' * 24, xml)
    if n != 1:
        raise ErrorMenus('MAINMENU.XML: no esta SetPlayer1()')
    ocultas = ['            hidePublicPCOnly(MAINMENU_MULTIPLAYER);']
    ocultas += ['            MAINMENU_%s:setVisible(0);' % f for f in OCULTAS]
    if ocultas[0] not in xml:
        raise ErrorMenus('MAINMENU.XML: no esta hidePublicPCOnly(MAINMENU_MULTIPLAYER);')
    nl = '\r\n' if '\r\n' in xml else '\n'
    return xml.replace(ocultas[0], nl.join(ocultas), 1)


# ------------------------------------------------------------------ un jugador

def singleplayer(xml):
    """Menu de un jugador sin Desafios: el boton se oculta y los de abajo suben 50 puntos."""
    if 'SINGLEPLAYER_CHALLENGE:setVisible(0);' in xml:
        return xml
    for boton_nombre in ('Singleplayer_CustomDuel', 'COOPCAMPAIGN', 'Singleplayer_Coop_Custom_Duel'):
        i = xml.index('<guiButton dataName="%s">' % boton_nombre)
        m = re.compile(r'<gPosition x="-460" y="(-?\d+)"/>').search(xml, i)
        if not m:
            raise ErrorMenus('SINGLEPLAYER.XML: %s no tiene gPosition x="-460"' % boton_nombre)
        y = int(m.group(1)) - 50
        xml = xml[:m.start()] + '<gPosition x="-460" y="%d"/>' % y + xml[m.end():]
    viejo = 'onShowSinglePlayer()\r\n' if 'onShowSinglePlayer()\r\n' in xml else 'onShowSinglePlayer()\n'
    if xml.count(viejo) != 1:
        raise ErrorMenus('SINGLEPLAYER.XML: no esta onShowSinglePlayer() una sola vez')
    return xml.replace(viejo, viejo + '            SINGLEPLAYER_CHALLENGE:setVisible(0);' +
                       viejo[len('onShowSinglePlayer()'):], 1)


# ------------------------------------------------------------------ tablas de texto

def textos(fs, original):
    """Mete MTG09_TEXT.XML y MTG09_TEXT_00N.BSF en `fs` (el WAD que arma update_wad09.py).

    original: el WAD del Title Update, del que se copia un XML igual para que el juego encuentre la carpeta."""
    for i, idioma in enumerate(IDIOMAS):
        entradas = [(tag, v[i]) for tag, v in TEXTOS.items()] + list(NOMBRES.items())
        fs[CARPETA_TEXTO + 'MTG09_TEXT_%s.BSF' % bsf09.IDIOMAS[idioma]] = bsf09.escribir(entradas)
    fs[CARPETA_TEXTO + 'MTG09_TEXT.XML'] = original[CARPETA_TEXTO + 'LOADING_CREDITS_TEXT.XML']
    return 2 * len(IDIOMAS)


# ------------------------------------------------------------------ main

def generar(game_root, pc_dir, destino):
    """Escribe las seis pantallas en `destino` a partir de los WAD de `game_root` y `pc_dir`.

    Devuelve [(nombre, tamano)] como los deja el instalador."""
    wad = os.path.join(game_root, 'data.wad')
    if not os.path.isfile(wad):
        raise ErrorMenus('no existe %s' % wad)
    pc = os.path.join(pc_dir, 'Data_Core.wad')
    if not os.path.isfile(pc):
        raise ErrorMenus('no existe %s (hace falta para DATA.XML)' % pc)
    datos, _ = wad12.leer(wad)
    pcdatos, _ = wad12.leer(pc)
    data_pc = pcdatos.get('DATA_CORE/DATA_ALL_PLATFORMS/DATA_REQUIRED/FRONTEND/DATA.XML')
    if data_pc is None:
        raise ErrorMenus('el Data_Core.wad de PC no trae FRONTEND/DATA.XML')
    os.makedirs(destino, exist_ok=True)
    salida = []
    for nombre, funcion in (('BACKGROUND3D.XML', lambda x: background3d(x)),
                            ('CAMPAIGN_PROGRESS_SOLO.XML', campana),
                            ('DATA.XML', lambda x: data(x, data_pc.decode('latin1'))),
                            ('HELP_AND_OPTIONS.XML', lambda x: help_and_options(x).replace('\n', '\r\n')),
                            ('MAINMENU.XML', mainmenu),
                            ('SINGLEPLAYER.XML', singleplayer)):
        clave = BASE + nombre
        if clave not in datos:
            raise ErrorMenus('data.wad no trae %s' % clave)
        xml = datos[clave].decode('latin1')
        nuevo = funcion(xml)
        if nuevo == xml:
            raise ErrorMenus('%s: la pantalla no cambio (¿otra version del juego?)' % nombre)
        with open(os.path.join(destino, nombre), 'w', encoding='latin1', newline='') as f:
            f.write(nuevo)
        salida.append((nombre, len(nuevo)))
    return salida


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--game', required=True, help='carpeta con el data.wad del jugador')
    ap.add_argument('--pc', required=True, help='carpeta con el Data_Core.wad de la version de PC')
    ap.add_argument('--out', required=True, help='carpeta donde dejar las seis pantallas (FrontEnd)')
    a = ap.parse_args()
    try:
        for nombre, tam in generar(a.game, a.pc, a.out):
            print('%-28s %6d bytes' % (nombre, tam))
    except ErrorMenus as e:
        sys.exit('menus09: %s' % e)
    return 0


if __name__ == '__main__':
    sys.exit(main())

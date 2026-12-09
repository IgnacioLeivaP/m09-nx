Put your own Magic 2009 (Xbox 360) files in this folder, then double-click build.bat.

Needed:
  - the game: the XBLA package, as it is (a file with a long hexadecimal name, about 281 MB,
    usually in 58410860\000D0000\B7CD776A8D5CFBEE4DAA5AF4A12ADDB109CFE32058),
    or its extracted files (default.xex, data.wad, Movies, Music, ...).
  - Title Update #3: its package (TU_1C42230_000010C000000.0000000000103, about 4 MB),
    or its extracted default.xexp and Update001.wad.
  - from the PC version of the same game (Magic: The Gathering - Duels of the Planeswalkers, 2009):
    Data_Core.wad and Data_DLC_0004.wad, copied from its installation folder. The updated
    executable reads its decks, campaigns and cards from there.

Optional:
  - the DLC packages (the 17 of 58410860\00000002), as they are.
  - icon.png or icon.jpg: the icon shown in the Homebrew Menu.
  - shader_capture: the folder the game writes next to the NRO on the SD card (shaders it builds
    while it runs). With it here, build.bat adds them and only remakes the shaders and the NRO.

Subfolders are fine: you can copy whole folders here (for example the 58410860 folder).
Compressed files (.zip, .7z, .rar) are not read: extract them here first.
Every file is checked by its SHA-256; files that are not needed are ignored.

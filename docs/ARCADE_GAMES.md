# Arcade games on the Space Invaders hardware

The games of MAME's two drivers for this family of boards
(`src/mame/midw8080/8080bw.cpp` and `mw8080bw.cpp`): an Intel 8080 at
1.9968 MHz, a 1-bit 256×224 framebuffer, the `RST 1` / `RST 2` screen
interrupts and the shift register. What changes from one game to another
is the memory map, the inputs, the color, the sound and sometimes an
extra chip. They are grouped by how hard it is to add them to xpire.

The name is MAME's short name, the name of the game's zip; the parent
is the set a clone comes from. The ROMs are not part of xpire: they are
copyrighted, and using them is legal only if you own the board or a
license.

| Tier | Games | What it takes |
|------|-------|---------------|
| [0](#tier-0) | 12 | Supported |
| [1](#tier-1) | 61 | Same machine as Space Invaders or Lunar Rescue |
| [2](#tier-2) | 24 | Color from PROMs, like Lunar Rescue and Ozma Wars |
| [3](#tier-3) | 14 | Color RAM |
| [4](#tier-4) | 26 | Special hardware |
| [5](#tier-5) | 31 | Midway, horizontal screen |

## Tier 0

**Supported.** Runs in xpire today; the frontend recognizes its folder.

| Name | Game | Year | Maker | Parent | MAME machine | Notes |
|------|------|------|-------|--------|--------------|-------|
| `lrescue` | Lunar Rescue | 1979 | Taito |  | `8080bw:lrescue` | The Lunar Rescue machine of xpire (LRESCUE). |
| `schaser` | Space Chaser (set 1) | 1979 | Taito |  | `8080bw:schaser` |  |
| `schasera` | Space Chaser (set 2) | 1979 | Taito | `schaser` | `8080bw:schaser` |  |
| `schaserb` | Space Chaser (set 3) | 1979 | Taito | `schaser` | `8080bw:schaser` |  |
| `schaserc` | Space Chaser (set 4) | 1979 | Taito | `schaser` | `8080bw:schaser` |  |
| `ozmawars` | Ozma Wars (set 1) | 1979 | SNK |  | `8080bw:ozmawars` | The Ozma Wars machine of xpire (OZMAWARS). |
| `ozmawars2` | Ozma Wars (set 2) | 1979 | SNK | `ozmawars` | `8080bw:ozmawars` | The Ozma Wars machine of xpire (OZMAWARS). |
| `ozmawars3` | Ozma Wars (set 3) | 1979 | SNK | `ozmawars` | `8080bw:ozmawars` | Added after MAME 0.260. The Ozma Wars machine of xpire (OZMAWARS). |
| `ozmawarsmr` | Ozma Wars (Model Racing bootleg) | 1979 | bootleg (Model Racing) | `ozmawars` | `8080bw:invnomb` | Space Invaders board without the mystery-ship sound. |
| `spaceph` | Space Phantoms (bootleg of Ozma Wars) | 1979 | bootleg? (Zilec Games) | `ozmawars` | `8080bw:invnomb` | Space Invaders board without the mystery-ship sound. |
| `solfight` | Solar Fight (bootleg of Ozma Wars) | 1979 | bootleg | `ozmawars` | `8080bw:invnomb` | Space Invaders board without the mystery-ship sound. |
| `invaders` | Space Invaders / Space Invaders M | 1978 | Taito / Midway |  | `mw8080bw:invaders` |  |

## Tier 1

**Same machine as Space Invaders or Lunar Rescue.** Same memory map, video and interrupts: the work is to load its chips, add it to the catalog of xpire/games.py and map its inputs (a few bootlegs read other ports or bits).

| Name | Game | Year | Maker | Parent | MAME machine | Notes |
|------|------|------|-------|--------|--------------|-------|
| `sisv1` | Space Invaders (SV Version rev 1) | 1978 | Taito | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `sisv2` | Space Invaders (SV Version rev 2) | 1978 | Taito | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `sisv3` | Space Invaders (SV Version rev 3) | 1978 | Taito | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `sisv` | Space Invaders (SV Version rev 4) | 1978 | Taito | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `sitv1` | Space Invaders (TV Version rev 1) | 1978 | Taito | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `sitv` | Space Invaders (TV Version rev 2) | 1978 | Taito | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `invadrmr` | Space Invaders (Model Racing) | 1978 | Taito / Model Racing | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `invaderl` | Space Invaders (Logitec) | 1978 | Taito / Logitec | `invaders` | `8080bw:invnomb` | Space Invaders board without the mystery-ship sound. |
| `invadernc` | Space Invaders (Nas Corp bootleg) | 1978 | bootleg (Nas Corp) | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `spcewars` | Space War (Sanritsu) | 1978 | Taito / Sanritsu | `invaders` | `8080bw:spcewars` | Own inputs; adds a speaker. |
| `spceking` | Space King | 1978 | Taito / Leijac | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `spcebttl` | Space Battle (Space Invaders bootleg) | 1978 | bootleg | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `cosmicmo` | Cosmic Monsters (version II) | 1979 | bootleg (Universal) | `invaders` | `8080bw:cosmicmo` | Own inputs. |
| `cosmicm2` | Cosmic Monsters 2 | 1979 | bootleg (Universal) | `invaders` | `8080bw:cosmicmo` | Own inputs. |
| `sinvzen` | Super Invaders (Zenitone-Microsec) | 1980? | Taito / Zenitone-Microsec | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `spaceat2` | Space Attack II (bootleg of Super Invaders) | 1980 | bootleg (Video Games UK) | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `invader4` | Space Invaders Part Four (bootleg of Space Attack II) | 1980 | bootleg | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `ultrainv` | Ultra Invaders | 1980 | Taito / Konami | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `spaceatt` | Space Attack (bootleg of Space Invaders) | 1978 | bootleg (Video Games GmbH) | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `spaceattbp` | Space Attack (bootleg of Space Invaders, bproms) | 1978 | bootleg (Video Games GmbH) | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `spaceatt2k` | Space Attack (bootleg of Space Invaders, 2k roms) | 1978 | bootleg (Video Games GmbH) | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `cosmicin` | Cosmic Invaders (bootleg of Space Invaders) | 1978 | bootleg | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `galmonst` | Galaxy Monsters (Laguna S.A. Spanish bootleg of Space Invaders) | 1978 | bootleg (Laguna S.A.) | `invaders` | `8080bw:invnomb` | Space Invaders board without the mystery-ship sound. |
| `invasion` | Invasion (Sidam) | 19?? | bootleg (Sidam) | `invaders` | `8080bw:invasion` | Own inputs. |
| `invasiona` | UFO Robot Attack (bootleg of Invasion, newer set) | 1979 | bootleg | `invaders` | `8080bw:invasion` | Own inputs. |
| `invasiona2` | UFO Robot Attack (bootleg of Invasion, older set) | 1979 | bootleg | `invaders` | `8080bw:invasion` | Own inputs. |
| `invasionb` | Invasion (Italian bootleg) | 1979 | bootleg | `invaders` | `8080bw:invasion` | Own inputs. |
| `invasionrz` | Invasion (bootleg set 1, R Z SRL Bologna) | 1979 | bootleg (R Z SRL Bologna) | `invaders` | `8080bw:invasion` | Own inputs. |
| `invasionrza` | Invasion (bootleg set 2, R Z SRL Bologna) | 1979 | bootleg (R Z SRL Bologna) | `invaders` | `8080bw:invasion` | Own inputs. |
| `invadersem` | Space Invaders (Electromar, Spanish) | 19?? | Electromar | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `superinv` | Super Invaders (bootleg set 1) | 1978 | bootleg | `invaders` | `8080bw:invnomb` | Space Invaders board without the mystery-ship sound. |
| `sinvemag` | Super Invaders (Emag bootleg set 1) | 1978 | bootleg (Emag) | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `sinvemag2` | Super Invaders (Emag bootleg set 2) | 1978 | bootleg (Emag) | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `searthin` | Super Earth Invasion (set 1) | 1980 | bootleg (Competitive Video) | `invaders` | `8080bw:invnomb` | Space Invaders board without the mystery-ship sound. |
| `searthina` | Super Earth Invasion (set 2) | 1980 | bootleg (Competitive Video) | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `searthinc` | Super Earth Invasion (Centromatic, Spanish) | 19?? | bootleg (Centromatic) | `invaders` | `8080bw:invaders` | Added after MAME 0.260. Space Invaders board. |
| `supinvsion` | Super Invasion (Electromar, Spanish) | 1979 | bootleg (Electromar / Irecsa) | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `cosmicbat` | Cosmic Battle (Recreativos Franco bootleg of Space Invaders) | 1979 | bootleg (Recreativos Franco) | `invaders` | `8080bw:cosmicbat` | Added after MAME 0.260. Own inputs. |
| `searthie` | Super Earth Invasion (set 3) | 1980 | bootleg (Electrocoin) | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `alieninv` | Alien Invasion | 19?? | bootleg (Margamatics) | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `alieninvp2` | Alien Invasion Part II | 19?? | bootleg | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `jspecter` | Jatre Specter (set 1) | 1979 | Taito / Jatre | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `jspecter2` | Jatre Specter (set 2) | 1979 | Taito / Jatre | `invaders` | `8080bw:invaders` | Space Invaders board. |
| `spacewr3` | Space War Part 3 | 1978 | bootleg | `invaders` | `8080bw:spcewars` | Own inputs; adds a speaker. |
| `swipeout` | Space Wipeout | 1978 | bootleg (Beyer and Brown) | `invaders` | `8080bw:spcewars` | Own inputs; adds a speaker. |
| `darthvdr` | Darth Vader (bootleg of Space Invaders) | 1978 | bootleg | `invaders` | `8080bw:darthvdr` | Own inputs and interrupts. |
| `tst_invd` | Space Invaders Test ROM | 19?? | <unknown> | `invaders` | `8080bw:invnomb` | Space Invaders board without the mystery-ship sound. |
| `invaddlx` | Space Invaders Deluxe | 1980 | Taito (Midway license) | `invadpt2` | `8080bw:invaders` | Space Invaders board. |
| `grescue` | Galaxy Rescue | 1979 | Taito (Universal license?) | `lrescue` | `8080bw:lrescue` | The Lunar Rescue machine of xpire (LRESCUE). |
| `mlander` | Moon Lander (bootleg of Lunar Rescue, set 1) | 1980 | bootleg (Leisure Time Electronics) | `lrescue` | `8080bw:lrescue` | The Lunar Rescue machine of xpire (LRESCUE). |
| `mlandera` | Moon Lander (bootleg of Lunar Rescue, set 2) | 1980 | bootleg (Leisure Time Electronics) | `lrescue` | `8080bw:lrescue` | Added after MAME 0.260. The Lunar Rescue machine of xpire (LRESCUE). |
| `lrescuem` | Lunar Rescue (Model Racing bootleg, set 1) | 1979 | bootleg (Model Racing) | `lrescue` | `8080bw:lrescue` | The Lunar Rescue machine of xpire (LRESCUE). |
| `lrescuem2` | Lunar Rescue (Model Racing bootleg, set 2) | 1979 | bootleg (Model Racing) | `lrescue` | `8080bw:lrescuem2` | Lunar Rescue with other sound. |
| `lrescueabl` | Lunar Rescue (Artic bootleg) | 1979 | bootleg (Artic) | `lrescue` | `8080bw:lrescue` | Added after MAME 0.260. The Lunar Rescue machine of xpire (LRESCUE). |
| `desterth` | Destination Earth (bootleg of Lunar Rescue) | 1979 | bootleg | `lrescue` | `8080bw:lrescue` | The Lunar Rescue machine of xpire (LRESCUE). |
| `escmars` | Escape from Mars (bootleg of Lunar Rescue) | 1980 | bootleg | `lrescue` | `8080bw:escmars` | Black and white video of the Midway board. |
| `resclunar` | Rescate Lunar (Spanish bootleg of Lunar Rescue) | 1980 | bootleg (Niemer S.A.) | `lrescue` | `8080bw:escmars` | Black and white video of the Midway board. |
| `galactic` | Galactica - Batalha Espacial | 1980? | Taito do Brasil |  | `8080bw:invnomb` | Space Invaders board without the mystery-ship sound. |
| `spacmiss` | Space Missile - Space Fighting Game | 1980? | bootleg? | `galactic` | `8080bw:invnomb` | Space Invaders board without the mystery-ship sound. |
| `starw` | Star Wars (bootleg of Galaxy Wars, set 1) | 1979 | bootleg | `galxwars` | `8080bw:invnomb` | Space Invaders board without the mystery-ship sound. |
| `spcking2ir` | Space King Part II (Space Invaders II bootleg) | 1980 | bootleg (Irecsa) | `invad2ct` | `mw8080bw:invaders` | Added after MAME 0.260. |

## Tier 2

**Color from PROMs, like Lunar Rescue and Ozma Wars.** The color of each 8x8 block comes from a PROM, as in ColorBoardScene: a new machine that reuses it.

| Name | Game | Year | Maker | Parent | MAME machine | Notes |
|------|------|------|-------|--------|--------------|-------|
| `sicv` | Space Invaders (CV Version, larger roms) | 1979 | Taito | `invaders` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `sicv1` | Space Invaders (CV Version, smaller roms) | 1979 | Taito | `invaders` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `spcewarla` | Space War (Leisure and Allied) | 1979 | bootleg (Leisure and Allied) | `invaders` | `8080bw:spcewarla` |  |
| `spacerng` | Space Ranger | 1978 | bootleg (Leisure Time Electronics) | `invaders` | `8080bw:spacerng` | Rotated the other way (ROT90). |
| `invadpt2` | Space Invaders Part II (Taito, bigger ROMs) | 1979 | Taito |  | `8080bw:invadpt2` | Space Invaders Part II board. |
| `invadpt2a` | Space Invaders Part II (Taito, smaller ROMs) | 1979 | Taito | `invadpt2` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `invadpt2br` | Space Invaders Part II (Brazil) | 1979 | Taito do Brasil | `invadpt2` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `moonbase` | Moon Base Zeta (set 1) | 1979 | Taito / Nichibutsu | `invadpt2` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `moonbasea` | Moon Base Zeta (set 2) | 1979 | Taito / Nichibutsu | `invadpt2` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `spcewarl` | Space War (Leijac Corporation) | 1979 | Konami (Leijac Corporation license) |  | `8080bw:invadpt2` | Space Invaders Part II board. |
| `spclaser` | Space Laser | 1980 | Konami (Taito license) | `spcewarl` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `intruder` | Intruder | 1980 | Konami (Game Plan license) | `spcewarl` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `laser` | Astro Laser (bootleg of Space Laser) | 1980 | bootleg (Leisure Time Electronics) | `spcewarl` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `steelwkr` | Steel Worker | 1980 | Taito |  | `8080bw:steelwkr` | Horizontal screen (ROT0). |
| `galxwars` | Galaxy Wars (Universal set 1) | 1979 | Universal |  | `8080bw:invadpt2` | Space Invaders Part II board. |
| `galxwars2` | Galaxy Wars (Universal set 2) | 1979 | Universal | `galxwars` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `galxwarst` | Galaxy Wars (Taito?) | 1979 | Universal (Taito license?) | `galxwars` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `galxwarst2` | Galaxy Wars (Taito) | 1979 | Universal (Taito Corporation license) | `galxwars` | `8080bw:invadpt2` | Space Invaders Part II board. |
| `starw1` | Star Wars (bootleg of Galaxy Wars, set 2) | 1979 | bootleg (Yamashita) | `galxwars` | `8080bw:starw1` |  |
| `invrvnge` | Invader's Revenge (set 1) | 1980? | Zenitone-Microsec Ltd. |  | `8080bw:invrvnge` | A 6802 CPU for the sound. |
| `invrvngea` | Invader's Revenge (set 2) | 1980? | Zenitone-Microsec Ltd. | `invrvnge` | `8080bw:invrvnge` | A 6802 CPU for the sound. |
| `invrvngeb` | Invader's Revenge (set 3) | 1980? | Zenitone-Microsec Ltd. | `invrvnge` | `8080bw:invrvnge` | A 6802 CPU for the sound. |
| `invrvngedu` | Invader's Revenge (Dutchford, single PCB) | 1980? | Zenitone-Microsec Ltd. (Dutchford license) | `invrvnge` | `8080bw:invrvnge` | A 6802 CPU for the sound. |
| `invrvngegw` | Invader's Revenge (Game World, single PCB) | 1980? | Zenitone-Microsec Ltd. (Game World license) | `invrvnge` | `8080bw:invrvnge` | A 6802 CPU for the sound. |

## Tier 3

**Color RAM.** The game writes the color of each block in a RAM of its own: a new video mode. Several have discrete or SN76477 sound.

| Name | Game | Year | Maker | Parent | MAME machine | Notes |
|------|------|------|-------|--------|--------------|-------|
| `schasercv` | Space Chaser (CV version - set 1) | 1979 | Taito | `schaser` | `8080bw:schasercv` |  |
| `schaserm` | Space Chaser (Model Racing bootleg) | 1979 | bootleg (Model Racing) | `schaser` | `8080bw:schaser` |  |
| `crashrd` | Crash Road (bootleg of Space Chaser) | 1979 | bootleg (Centromatic) | `schaser` | `8080bw:crashrd` |  |
| `lupin3` | Lupin III (set 1) | 1980 | Taito |  | `8080bw:lupin3` |  |
| `lupin3a` | Lupin III (set 2) | 1980 | Taito | `lupin3` | `8080bw:lupin3a` |  |
| `polaris` | Polaris (latest version) | 1980 | Taito |  | `8080bw:polaris` |  |
| `polarisa` | Polaris (second revision) | 1980 | Taito | `polaris` | `8080bw:polaris` |  |
| `polarisb` | Polaris (first revision) | 1980 | Taito | `polaris` | `8080bw:polaris` |  |
| `polariso` | Polaris (original version) | 1980 | Taito | `polaris` | `8080bw:polaris` |  |
| `polarisbr` | Polaris (Brazil) | 1981 | Taito do Brasil | `polaris` | `8080bw:polaris` |  |
| `ballbomb` | Balloon Bomber | 1980 | Taito |  | `8080bw:ballbomb` |  |
| `indianbt` | Indian Battle | 1980 | Taito |  | `8080bw:indianbt` |  |
| `indianbtbr` | Indian Battle (Brazil) | 1983 | Taito do Brasil | `indianbt` | `8080bw:indianbtbr` |  |
| `cosmo` | Cosmo | 1979 | TDS & MINTS |  | `8080bw:cosmo` | Rotated the other way (ROT90). |

## Tier 4

**Special hardware.** Encrypted or scrambled ROMs, ROM banks, another video, a light gun, or a CPU that is not an 8080: each one is a study of its own.

| Name | Game | Year | Maker | Parent | MAME machine | Notes |
|------|------|------|-------|--------|--------------|-------|
| `spacecom` | Space Combat (bootleg of Space Invaders) | 1979 | bootleg | `invaders` | `8080bw:spacecom` | Its own video. |
| `sflush` | Straight Flush | 1979 | Taito |  | `8080bw:sflush` | Its CPU is a Motorola 6800, not an 8080. |
| `vortex` | Vortex | 1980 | Zilec Electronics |  | `8080bw:vortex` | Scrambled data lines. |
| `rollingc` | Rolling Crash / Moon Base | 1979 | Nichibutsu |  | `8080bw:rollingc` |  |
| `mraker` | Moon Raker | 1980 | Nichibutsu |  | `8080bw:mraker` | Added after MAME 0.260. |
| `yosakdon` | Yosaku to Donbei (set 1) | 1979 | Wing |  | `8080bw:yosakdon` |  |
| `yosakdona` | Yosaku to Donbei (set 2) | 1979 | Wing | `yosakdon` | `8080bw:yosakdon` |  |
| `shuttlei` | Shuttle Invader | 1979 | Omori Electric Co., Ltd. |  | `8080bw:shuttlei` | Its own video. |
| `skylove` | Sky Love | 1979 | Omori Electric Co., Ltd. |  | `8080bw:shuttlei` | Its own video. |
| `claybust` | Claybuster | 1978 | Model Racing |  | `8080bw:claybust` | Light gun. |
| `gunchamp` | Gun Champ | 1980 | Model Racing |  | `8080bw:claybust` | Light gun. |
| `cane` | Cane (prototype) | 1979? | Model Racing |  | `8080bw:cane` |  |
| `orbite` | Orbite (prototype) | 1979? | Model Racing |  | `8080bw:orbite` |  |
| `astropal` | Astropal | 1980? | Sidam? |  | `8080bw:astropal` |  |
| `attackfc` | Attack Force (encrypted) | 1979? | Electronic Games Systems |  | `8080bw:attackfc` | Encrypted ROM. |
| `attackfcu` | Attack Force (unencrypted) | 1979? | bootleg? | `attackfc` | `8080bw:attackfcu` |  |
| `invmulti` | Space Invaders Multigame (M8.03D) | 2002 | hack (Braze Technologies) |  | `8080bw:invmulti` | ROM banks (a multigame). |
| `invmultim3a` | Space Invaders Multigame (M8.03A) | 2002 | hack (Braze Technologies) | `invmulti` | `8080bw:invmulti` | ROM banks (a multigame). |
| `invmultim2c` | Space Invaders Multigame (M8.02C) | 2002 | hack (Braze Technologies) | `invmulti` | `8080bw:invmulti` | ROM banks (a multigame). |
| `invmultim2a` | Space Invaders Multigame (M8.02A) | 2002 | hack (Braze Technologies) | `invmulti` | `8080bw:invmulti` | ROM banks (a multigame). |
| `invmultim1a` | Space Invaders Multigame (M8.01A) | 2002 | hack (Braze Technologies) | `invmulti` | `8080bw:invmulti` | ROM banks (a multigame). |
| `invmultit3d` | Space Invaders Multigame (T8.03D) | 2002 | hack (Braze Technologies) | `invmulti` | `8080bw:invmulti` | ROM banks (a multigame). |
| `invmultis3a` | Space Invaders Multigame (S0.83A) | 2002 | hack (Braze Technologies) | `invmulti` | `8080bw:invmulti` | ROM banks (a multigame). |
| `invmultis2a` | Space Invaders Multigame (S0.82A) | 2002 | hack (Braze Technologies) | `invmulti` | `8080bw:invmulti` | ROM banks (a multigame). |
| `invmultis1a` | Space Invaders Multigame (S0.81A) | 2002 | hack (Braze Technologies) | `invmulti` | `8080bw:invmulti` | ROM banks (a multigame). |
| `invmultip` | Space Invaders Multigame (prototype) | 2002 | hack (Braze Technologies) | `invmulti` | `8080bw:invmulti` | ROM banks (a multigame). |

## Tier 5

**Midway, horizontal screen.** The older Midway games (1975-1980): the screen is not rotated, the controls are analog (wheels, periscope, potentiometers) and the score is often on 7-segment displays outside the screen.

| Name | Game | Year | Maker | Parent | MAME machine | Notes |
|------|------|------|-------|--------|--------------|-------|
| `seawolf` | Sea Wolf (set 1) | 1976 | Dave Nutting Associates / Midway |  | `mw8080bw:seawolf` | Periscope. |
| `seawolfo` | Sea Wolf (set 2) | 1976 | Dave Nutting Associates / Midway | `seawolf` | `mw8080bw:seawolf` | Periscope. |
| `seawolfa` | Sea Wolf (set 3) | 1976 | Dave Nutting Associates / Midway | `seawolf` | `mw8080bw:seawolf` | Added after MAME 0.260. Periscope. |
| `gunfight` | Gun Fight (set 1) | 1975 | Dave Nutting Associates / Midway |  | `mw8080bw:gunfight` | The first arcade game with a microprocessor. |
| `gunfighto` | Gun Fight (set 2) | 1975 | Dave Nutting Associates / Midway | `gunfight` | `mw8080bw:gunfight` | The first arcade game with a microprocessor. |
| `tornbase` | Tornado Baseball / Ball Park | 1976 | Dave Nutting Associates / Midway / Taito |  | `mw8080bw:tornbase` |  |
| `280zzzap` | 280-ZZZAP (set 1) | 1976 | Dave Nutting Associates / Midway |  | `mw8080bw:zzzap` | Steering wheel and pedal. |
| `280zzzapa` | 280-ZZZAP (set 2) | 1976 | Dave Nutting Associates / Midway | `280zzzap` | `mw8080bw:zzzap` | Added after MAME 0.260. Steering wheel and pedal. |
| `maze` | Amazing Maze | 1976 | Midway |  | `mw8080bw:maze` |  |
| `boothill` | Boot Hill | 1977 | Dave Nutting Associates / Midway |  | `mw8080bw:boothill` |  |
| `checkmat` | Checkmate (set 1) | 1977 | Dave Nutting Associates / Midway |  | `mw8080bw:checkmat` |  |
| `checkmata` | Checkmate (set 2) | 1977 | Dave Nutting Associates / Midway | `checkmat` | `mw8080bw:checkmat` | Added after MAME 0.260. |
| `desertgu` | Desert Gun | 1977 | Dave Nutting Associates / Midway |  | `mw8080bw:desertgu` |  |
| `roadrunm` | Road Runner (Midway) | 1977 | Midway | `desertgu` | `mw8080bw:desertgu` |  |
| `dplay` | Double Play | 1977 | Midway |  | `mw8080bw:dplay` |  |
| `lagunar` | Laguna Racer | 1977 | Midway |  | `mw8080bw:lagunar` | Steering wheel and pedal. |
| `gmissile` | Guided Missile | 1977 | Midway |  | `mw8080bw:gmissile` |  |
| `m4` | M-4 | 1977 | Midway |  | `mw8080bw:m4` |  |
| `clowns` | Clowns (rev. 2) | 1978 | Midway |  | `mw8080bw:clowns` |  |
| `clowns1` | Clowns (rev. 1) | 1978 | Midway | `clowns` | `mw8080bw:clowns` |  |
| `spacwalk` | Space Walk | 1978 | Midway |  | `mw8080bw:spacwalk` |  |
| `einning` | Extra Inning / Ball Park II | 1978 | Midway / Taito |  | `mw8080bw:dplay` |  |
| `shuffle` | Shuffleboard | 1978 | Midway |  | `mw8080bw:shuffle` |  |
| `dogpatch` | Dog Patch | 1977 | Midway |  | `mw8080bw:dogpatch` |  |
| `spcenctr` | Space Encounters | 1980 | Midway |  | `mw8080bw:spcenctr` |  |
| `phantom2` | Phantom II | 1979 | Midway |  | `mw8080bw:phantom2` |  |
| `bowler` | Bowling Alley | 1978 | Midway |  | `mw8080bw:bowler` |  |
| `blueshrk` | Blue Shark (Midway) | 1978 | Midway |  | `mw8080bw:blueshrk` |  |
| `blueshrkmr` | Blue Shark (Model Racing bootleg, set 1) | 1978 | bootleg (Model Racing) | `blueshrk` | `mw8080bw:blueshrk` |  |
| `blueshrkmr2` | Blue Shark (Model Racing bootleg, set 2) | 1978 | bootleg (Model Racing) | `blueshrk` | `mw8080bw:blueshrk` |  |
| `invad2ct` | Space Invaders II (Midway, cocktail) | 1980 | Midway |  | `mw8080bw:invad2ct` | Cocktail cabinet, two players face to face. |

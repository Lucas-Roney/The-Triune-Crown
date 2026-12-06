"""THE TRIUNE CROWN.  Run: python main.py   (needs pygame or pygame-ce)"""
import asyncio
import json
import math
import os
import random
import sys

import pygame

W, H = 640, 360
VIEW = pygame.Rect(0, 20, 640, 200)       # top area: map / battle / tabs

# ===================== DATA (edit content here) =====================
ARMOR_K = 120                 # armor reduction = armor / (armor + K)
DODGE_K = 160                 # dodge = agility / (agility + K)
CRIT_MULT = 1.75
POINTS_PER_LEVEL = 3
WAVE_HEAL = 0.0               # Life restored between waves (the shield always refills); Guard skills add more
THRONE_HEAL = 0.35            # the same, between the long rounds of the final battle
BAG_SIZE = 40
SAVE_FILE = "triune_save.json"
AUTOSAVE_SECONDS = 3
SAVE_VERSION = 5          # raise when the save layout changes
SKILL_RENAMES = {}        # {"old_id": "new_id"} keeps a learned skill after renaming it
SKILL_REFUNDS = {}        # {"removed_id": points}; any other unknown id gives back 1 point
BASE = {"life": 100, "dmg": 7, "armor": 0, "aspd": 1.0, "magic": 0, "agility": 0, "divinity": 0, "crit": 5}
ATTRS = {  # stat: (name, short name, gain per attribute point, help)
    "life": ("Max Life", "Life", 14, "Damage you can take before falling."),
    "dmg": ("Damage", "Damage", 2, "Physical damage per hit. Brutes resist 25% of it."),
    "armor": ("Armor", "Armor", 4, "Reduces normal (not special) damage taken."),
    "aspd": ("Attack Speed", "Speed", 3, "How often you attack."),
    "magic": ("Magic", "Magic", 2, "Extra magic damage per hit. Double against healers and delays their healing."),
    "agility": ("Agility", "Agility", 3, "Chance to dodge enemy attacks."),
    "divinity": ("Divinity", "Divinity", 3, "Luck: more crits, more drops, better rarity."),
}
SLOTS = ["weapon", "shield", "chest", "gloves", "ring", "amulet", "relic", "orb"]
SLOT_NAMES = {"weapon": ("Weapon", "Wpn", "Weapons"), "shield": ("Shield", "Shd", "Shields"),
              "chest": ("Chestplate", "Chs", "Chestplates"), "gloves": ("Gloves", "Glv", "Gloves"),
              "ring": ("Ring", "Rng", "Rings"), "amulet": ("Amulet", "Aml", "Amulets"),
              "relic": ("Relic", "Rel", "Relics"), "orb": ("Orb", "Orb", "Orbs")}
SLOT_UNLOCK = {  # slot: (kind, value, hint)   "node" = location cleared, "shard" = shards held
    "gloves": ("node", 2, "Clear Wolf Run"), "ring": ("shard", 1, "Claim 1 crown shard"),
    "amulet": ("node", 8, "Clear Lava Ford"), "orb": ("shard", 2, "Claim 2 crown shards"),
    "relic": ("node", 13, "Clear Howling Peak")}
ITEM_KINDS = {"weapon": ["Sword", "Axe", "Spear"], "shield": ["Buckler", "Kite Shield", "Ward"],
              "chest": ["Jerkin", "Mail", "Plate"], "gloves": ["Wraps", "Gloves", "Gauntlets"],
              "ring": ["Band", "Signet", "Loop"], "amulet": ["Pendant", "Talisman", "Choker"],
              "relic": ["Idol", "Tome", "Horn"], "orb": ["Orb", "Sphere", "Eye"]}
GEAR_AFFINITY = {  # main, then secondary, then (rarer) third
    "weapon": ("dmg", "aspd", "magic"), "shield": ("armor", "life", "magic"),
    "chest": ("life", "armor", "dmg"), "gloves": ("aspd", "dmg", "agility")}
CHARM_AFFINITY = {  # main focus, then the two things it can also carry
    "ring": ("agility", ("dmg", "aspd")), "amulet": ("divinity", ("life", "armor")),
    "orb": ("magic", ("dmg", "life"))}
WILD = ("agility", "magic", "divinity")      # relics
STAT_BASE = {"life": 18, "dmg": 3.2, "armor": 4.5, "aspd": 4, "magic": 2.8, "agility": 4, "divinity": 4}
SLOW_STATS = ("aspd", "agility", "divinity")    # grow more slowly with item level
MATERIALS = [(1, "Wooden", (150, 105, 65)), (4, "Iron", (140, 145, 160)),
             (9, "Steel", (195, 205, 220)), (15, "Sunforged", (235, 200, 120))]  # min item level
RARITIES = [  # name, colour, power, 2nd chance, 3rd chance, percent chance, percent size, scrap
    ("Normal", (185, 185, 190), 1.0, .10, .02, 0, 0, 5),
    ("Uncommon", (90, 215, 100), 1.2, .30, .08, .06, 6, 10),
    ("Rare", (80, 145, 255), 1.45, .55, .20, .15, 9, 20),
    ("Epic", (180, 95, 240), 1.8, .80, .40, .25, 12, 40),
    ("Royal", (255, 200, 50), 2.25, 1.0, .60, .35, 16, 80),
    ("Mythical", (235, 60, 60), 2.8, 1.0, .80, .45, 21, 160),     # not dropping yet
    ("Holy", (255, 255, 255), 3.5, 1.0, 1.0, .55, 27, 320),       # not dropping yet
]
ABILITIES = [  # one per crown shard: name, short, description. Once per battle.
    ("Verdant Strike", "Strike", "Hits your target for 4x Damage + Magic."),
    ("Ember Burst", "Burst", "Burns every enemy for 3 seconds."),
    ("Crystal Defense", "Crystal", "A crystal shield blocks 50% of the next attack."),
]
def _foe(name, art, kind="grunt", **extra):
    base = {"grunt": dict(hp=26, dmg=5, delay=2.0, xp=6), "swift": dict(hp=18, dmg=4, delay=1.4, xp=5),
            "healer": dict(hp=30, dmg=3, delay=2.8, xp=10, ai="healer"),
            "brute": dict(hp=70, dmg=14, delay=4.0, xp=18, ai="heavy"),
            "tough": dict(hp=40, dmg=7, delay=2.5, xp=9)}[kind]
    return {**base, "name": name, "art": art, **extra}


RED, DARK = (225, 50, 50), (140, 20, 35)
DEATH_COLORS = {
    "wolf": (RED, DARK), "boar": (RED, DARK), "scorpion": (RED, (110, 40, 30)), "hound": (RED, (255, 140, 40)),
    "fox": (RED, DARK), "ogre": (RED, DARK), "yeti": (RED, (200, 220, 240)), "spider": ((170, 210, 60), (90, 120, 30)),
    "slime": ((90, 220, 90), (40, 140, 60)), "shroom": ((190, 200, 110), (120, 90, 150)),
    "treant": ((120, 80, 40), (80, 170, 70)), "shaman": ((90, 160, 255), (190, 230, 255)),
    "cultist": ((90, 150, 255), (170, 120, 255)), "witch": ((110, 190, 255), (230, 245, 255)),
    "seraph": ((150, 200, 255), (255, 240, 180)), "magma": ((255, 140, 40), (200, 50, 20)),
    "imp": ((255, 120, 50), (90, 40, 40)), "golem": ((120, 110, 105), (255, 140, 40)),
    "crystal": ((130, 235, 255), (230, 250, 255)), "wisp": ((200, 235, 255), (140, 190, 255)),
    "beetle": ((120, 200, 215), (60, 100, 130)), "knight": ((130, 125, 150), (200, 190, 255)),
    "thornlord": ((70, 190, 70), (150, 230, 90)), "tyrant": ((255, 120, 30), (255, 200, 70)),
    "guard_thorn": ((70, 190, 70), (150, 230, 90)),
    "squire_thorn": ((70, 190, 70), (150, 230, 90)),
    "guard_ember": ((255, 120, 30), (255, 200, 70)),
    "squire_ember": ((255, 120, 30), (255, 200, 70)),
    "guard_frost": ((120, 200, 255), (225, 245, 255)),
    "squire_frost": ((120, 200, 255), (225, 245, 255)),
    "queen": ((120, 200, 255), (225, 245, 255)), "monarch": ((140, 80, 200), (200, 160, 255)),
}


def _boss(name, art, hp, dmg, delay, xp, summons):
    return dict(name=name, art=art, hp=hp, dmg=dmg, delay=delay, xp=xp, ai="heavy", boss=summons)


ENEMIES = {  # hp, dmg, seconds per attack, xp, art model, behaviour
    # Verdant March
    "slime": _foe("Moss Slime", "slime"), "shroom": _foe("Spore Cap", "shroom", "tough"),
    "wolf": _foe("Pack Wolf", "wolf", "swift"), "spider": _foe("Thicket Spider", "spider", "swift"),
    "boar": _foe("Bristle Boar", "boar", "tough"), "shaman": _foe("Bog Shaman", "shaman", "healer"),
    "ogre": _foe("Ogre Brute", "ogre", "brute"), "treant": _foe("Gnarled Treant", "treant", "brute"),
    "thornlord": _boss("The Thorn Lord", "thornlord", 210, 17, 3.4, 60, ("wolf", "spider")),
    # Ember Wastes
    "magma": _foe("Magma Blob", "magma"), "imp": _foe("Ash Imp", "imp", "swift"),
    "scorpion": _foe("Scald Scorpion", "scorpion", "tough"), "hound": _foe("Cinder Hound", "hound", "swift"),
    "cultist": _foe("Ash Cultist", "cultist", "healer"), "golem": _foe("Basalt Golem", "golem", "brute"),
    "tyrant": _boss("Ember Tyrant", "tyrant", 250, 19, 3.2, 80, ("hound", "cultist")),
    # Frostveil
    "crystal": _foe("Living Shard", "crystal"), "snow": _foe("Rime Fox", "fox", "swift"),
    "wisp": _foe("Frost Wisp", "wisp", "swift"), "beetle": _foe("Glacier Beetle", "beetle", "tough"),
    "witch": _foe("Ice Witch", "witch", "healer"), "yeti": _foe("Yeti", "yeti", "brute"),
    "queen": _boss("The Frost Queen", "queen", 280, 17, 2.8, 100, ("snow", "wisp")),
    # Ascension
    "knight": _foe("Hollow Knight", "knight", "brute"), "seraph": _foe("Fallen Seraph", "seraph", "healer"),
    "monarch": _boss("The Hollow Monarch", "monarch", 600, 24, 3.0, 200, ()),
    "guard_thorn": _foe("Thorn Guard", "knight", hp=100, dmg=9, delay=2.8, xp=25),
    "guard_ember": _foe("Ember Guard", "knight", hp=92, dmg=10, delay=2.6, xp=25),
    "guard_frost": _foe("Frost Guard", "knight", hp=100, dmg=8, delay=2.8, xp=25),
    # the three guards at full strength, each fought alone with two squires
    "warden_thorn": _boss("Thorn Warden", "guard_thorn", 330, 14.5, 2.8, 70, ("squire_thorn", "squire_thorn")),
    "warden_ember": _boss("Ember Warden", "guard_ember", 272, 19.5, 2.6, 70, ("squire_ember", "squire_ember")),
    "warden_frost": _boss("Frost Warden", "guard_frost", 288, 17.5, 2.8, 70, ("squire_frost", "squire_frost")),
    "squire_thorn": _foe("Thorn Squire", "squire_thorn", hp=34, dmg=5, delay=2.4, xp=8),
    "squire_ember": _foe("Ember Squire", "squire_ember", hp=32, dmg=5, delay=2.2, xp=8),
    "squire_frost": _foe("Frost Squire", "squire_frost", hp=34, dmg=5, delay=2.4, xp=8),
}
BOSSES = {  # crown bosses with their own layered model and special attack (times in seconds)
    "thornlord": dict(jewel=0, special="VINE SMASH", every=7.0, charge=2.4, slam=0.45, mult=2.4, delay=2.8,
                      hits=(1, 1), pierce=True, banner=(26, 46, 30),
                      note="VINE SMASH: long wind-up, huge hit, ignores armor.",
                      intro="Another weed in my garden? The shard stays with me.",
                      phase2="Up, my roots! Mind your manners, guests!",
                      phase3="You've trampled enough. PRUNING TIME!",
                      death="My... prize petals..."),
    "tyrant": dict(jewel=1, special="FLAME BREATH", every=7.5, charge=1.6, slam=1.0, mult=0.42, delay=2.8,
                   hits=(4, 6), pierce=False, banner=(60, 28, 24),
                   note="FLAME BREATH: 4-6 quick hits. Each can be dodged or shielded.",
                   intro="A visitor! Come closer, I've been warming up.",
                   phase2="Stoke the forges! Everyone join the barbecue!",
                   phase3="NOW you've made me boil over!",
                   death="Snuffed... like a birthday candle..."),
    "queen": dict(jewel=2, special="ICE SHIELD", charge=0.9, ward=5.0, wait=4.0, slam=1.0, delay=2.4, ice=0.09,
                  hits=(0, 0), pierce=False, banner=(28, 44, 82), minions={"snow": "poison", "wisp": "burn"},
                  note="ICE SHIELD blocks hits until broken. She still attacks.",
                  intro="Hush. The wind calls.",
                  phase2="Forgive me for turning a cold shoulder.",
                  phase3="Enough thawing. FREEZE!",
                  death="My crystals... They're puddles."),
    "monarch": dict(jewel=3, special="OBLIVION BEAM", every=10.0, charge=2.8, slam=0.6, mult=2.8, delay=3.0,
                    hits=(1, 1), pierce=True, fx="beam", banner=(34, 20, 58), guards=14.0, nododge=True,
                    hole=dict(every=15.0, charge=0.8, ward=3.0),
                    note="BEAM ignores armor AND dodge (shield it). BLACK HOLE makes him immune. Calls guards.",
                    intro="Bend to my will.",
                    phase2="Surrender your mind!",
                    phase3="ENOUGH. I will unravel your soul!",
                    death="Impossible... the crown... chose you."),
    "guard_thorn": dict(minor=True, special="SMASH", every=8.0, charge=1.8, slam=0.45, mult=1.8, delay=2.8,
                        hits=(1, 1), pierce=True, fx="roots", note="Poisons. SMASH ignores armor."),
    "guard_ember": dict(minor=True, special="BREATH", every=9.0, charge=1.4, slam=0.8, mult=0.4, delay=2.6,
                        hits=(3, 4), pierce=False, fx="flame", note="Burns. BREATH hits several times."),
    "guard_frost": dict(minor=True, special="ICE SHIELD", charge=0.8, ward=4.0, wait=7.0, slam=1.0, delay=2.8, ice=0.1,
                        hits=(0, 0), pierce=False, repeat=True, fx="ward",
                        note="Rimed. ICE SHIELD blocks hits until broken."),
}
_WARDENS = {  # theme: (changes from the guard's pattern, intro, summon line, enraged line, last words)
    "thorn": (dict(every=7.0, mult=2.1, banner=(26, 46, 30), note="Poisons. SMASH ignores armor. Calls two squires."),
              "This realm is not for your kind.", "Squires! Bring your thorns!", "I will bury you!",
              "The ground shall crumble."),
    "ember": (dict(every=7.5, hits=(4, 5), banner=(60, 28, 24), note="Burns. BREATH hits several times. Calls two squires."),
              "Your soul burns with determination.", "Squires! Leave only ashes.", "I was born of the sun. You can not win!",
              "Night shall overtake the sky."),
    "frost": (dict(ward=4.5, wait=7.0, ice=0.09, banner=(28, 44, 82), note="Rimed. ICE SHIELD blocks hits until broken. Calls two squires."),
              "Freeze. Your journey ends here.", "Squires! fortify this place.", "Winter is inevitable.",
              "You are truly worthy of King's presence."),
}
for _theme, (_change, *_lines) in _WARDENS.items():
    BOSSES["warden_" + _theme] = {**BOSSES["guard_" + _theme], "minor": False, **_change,
                                  **dict(zip(("intro", "phase2", "phase3", "death"), _lines))}
MODS = {  # name: (label, colour, description)
    "poison": ("Poison", (120, 230, 80), "Its hits cut your damage by 25% for 4s."),
    "burn": ("Burn", (255, 140, 45), "Its hits set you on fire for 4s."),
    "rimed": ("Rimed", (150, 220, 255), "Frost crust: takes 25% less damage."),
    "armored": ("Armored", (196, 188, 214), "Hard plating: takes 25% less damage."),
}
CARRIERS = {  # ability: {creature that can have it: why}. Waves pick randomly among these.
    "poison": {"shroom": "Toxic spores", "spider": "Venomous fangs", "scorpion": "Venom-tipped tail",
               "witch": "Bubbling hex brew", "guard_thorn": "Barbed vines", "warden_thorn": "Barbed vines",
               "squire_thorn": "Barbed vines"},
    "burn": {"magma": "Molten body", "imp": "Playing with fire", "hound": "Smouldering bite",
             "wisp": "Cold fire still scalds", "seraph": "Blazing halo", "guard_ember": "Furnace heart",
             "warden_ember": "Furnace heart", "squire_ember": "Furnace heart"},
    "rimed": {"crystal": "Frozen facets", "beetle": "Iced-over shell", "yeti": "Frost-matted fur",
              "guard_frost": "Glacier plate", "warden_frost": "Glacier plate", "squire_frost": "Glacier plate"},
    "armored": {"golem": "Solid basalt hide", "knight": "Starforged plate"},
}
INNATE = {"golem": "armored", "knight": "armored",          # these always have theirs
          **{f"{rank}_{theme}": mod for rank in ("guard", "warden", "squire")
             for theme, mod in (("thorn", "poison"), ("ember", "burn"), ("frost", "rimed"))}}
AILMENTS = {"poison": "Your damage is 25% lower.", "burn": "Losing health over time."}
POISON_CUT, BURN_SHARE, STATUS_TIME = 0.25, 0.18, 4.0     # burn: share of enemy damage per second
DROP_TABLE = [  # from item level: weights for Normal, Uncommon, Rare, Epic, Royal
    (1, (100,)), (3, (90, 10)), (4, (80, 20)), (5, (70, 26, 4)), (7, (55, 33, 12)),
    (9, (44, 35, 18, 3)), (12, (32, 34, 25, 9)), (14, (25, 32, 28, 12, 3)), (19, (10, 22, 33, 25, 10)),
]
REGION_X = [0, 495, 1080, 1605, 1950]      # map borders between regions
ROADS = {  # node: points its road bends through on the way from the node before it
    1: [(66, 122)], 2: [(152, 126)], 3: [(222, 138)], 4: [(288, 118), (308, 142)], 5: [(386, 138), (406, 112)],
    6: [(472, 122), (496, 124), (520, 138)], 7: [(580, 130), (598, 104)], 8: [(662, 92), (684, 116)],
    9: [(735, 112), (760, 140)], 10: [(812, 146), (834, 112)], 11: [(890, 96), (912, 118)], 12: [(970, 124)],
    13: [(1049, 114), (1080, 118), (1105, 106)], 14: [(1170, 112), (1190, 142)], 15: [(1245, 146), (1262, 108)],
    16: [(1322, 92), (1346, 130)], 17: [(1400, 150), (1424, 126)], 18: [(1480, 106), (1500, 128)],
    19: [(1569, 118), (1605, 112), (1642, 130)], 20: [(1750, 100), (1790, 112)],
}
RIVERS = [  # region, flow from top to bottom
    (0, [(318, -10), (338, 38), (328, 84), (350, 140), (336, 176), (348, 210)]),
    (0, [(214, -10), (236, 36), (230, 62), (262, 84), (300, 74), (329, 80)]),     # the stream feeding the bog
    (1, [(833, -10), (809, 44), (819, 90), (781, 150), (793, 210)]),
    (2, [(1337, -10), (1353, 46), (1319, 88), (1329, 130), (1315, 172), (1329, 210)]),
]
BORDERS = [(495, 124), (1080, 118), (1605, 112)]     # x of each region border and the y of its gate
SMOKE = [(612, 54), (1041, 88), (987, 96), (1430, 71), (60, 66)]     # chimneys that puff on the map
SKILL_POINT_EVERY = 2                      # bonus skill point every N levels (+1 per first clear)
SHIELD_COST = 0.15                         # Energy Shield: Max Life given up
SHIELD_SIZE = 0.45                         # shield strength as a share of Max Life
SHIELD_DELAY, SHIELD_REGEN = 3.0, 0.08     # seconds untouched before regrowing, share regrown per second
TIER_GATE = {3: 2, 4: 5}                   # tier: skills needed in OTHER branches (keeps builds rounded)
SKILL_COLORS = {"Core": (190, 120, 255), "Might": (240, 95, 80), "Guard": (90, 160, 255),
                "Tempo": (250, 205, 70), "Arcane": (80, 225, 220), "Shadow": (130, 220, 100),
                "Divine": (255, 240, 190),
                "Verdant": (110, 235, 130), "Ember": (255, 130, 80), "Crystal": (140, 220, 255)}


DOUBLE_WINDOW = 0.3                        # seconds between clicks for a Double Slash
RESPEC_BASE = 15                           # respec price in forge scrap = this + points refunded
ANGLES = {"Might": 0, "Shadow": 60, "Divine": 120, "Guard": 180, "Arcane": 240, "Tempo": 300}
BRANCH_DIR = {b: (math.cos(math.radians(a)), math.sin(math.radians(a))) for b, a in ANGLES.items()}
SHARD_LINES = {"Verdant": 0, "Ember": 1, "Crystal": 2}   # branch -> crown shard that unlocks it
# Path shape, in row order: (steps out, side, cost, needs ANY of these row numbers; none = the core).
# Row 0 forks into two themed sides (1-2 and 3-4) which rejoin at 5; an 8th skill is a detour to the capstone.
SHAPE = [(1, 0, 1, ()), (2, 1, 1, (0,)), (3, 1, 2, (1,)), (2, -1, 1, (0,)), (3, -1, 2, (3,)),
         (4, 0, 3, (2, 4)), (5, 0, 4, (5,))]
SHAPE_LONG = SHAPE[:6] + [(4, -1.8, 2, (4,)), (5, 0, 4, (5, 6))]
# Might keeps Double Slash on its centre line, early, with the two side paths around it
SHAPE_MIGHT = [(1, 0, 1, ()), (2, 0, 1, (0,)), (2, 1.7, 1, (0,)), (3, 1.4, 2, (2,)), (2, -1.7, 1, (0,)),
               (3, -1.4, 2, (4,)), (4, 0, 3, (3, 5)), (5, 0, 4, (6,))]


def _branch(branch, rows):
    """rows: (id, name, label, effects, description), matching SHAPE (or three in a line for shard paths)."""
    ids, out = [r[0] for r in rows], {}
    for n, (i, name, label, fx, desc) in enumerate(rows):
        if branch in SHARD_LINES:
            cost, needs = (2, 2, 3)[n], (ids[n - 1],) if n else ()
            pos = ((SHARD_LINES[branch] - 1) * 100, -440 - 64 * n)
        else:
            step, side, cost, req = (SHAPE_MIGHT if branch == "Might" else SHAPE_LONG if len(rows) == 8 else SHAPE)[n]
            (ux, uy), r = BRANCH_DIR[branch], 62 + 62 * (step - 1)
            pos = (round(ux * r - uy * side * 28), round(uy * r + ux * side * 28))
            needs = tuple(ids[q] for q in req) or ("shield",)
        out[i] = (name, label, branch, cost, pos, needs, fx, desc)
    return out


SKILLS = {  # id: (name, short label, branch, cost/tier, position, needs, effects, description)
    "shield": ("Energy Shield", "ES", "Core", 1, (0, 0), (), {},
               "Lose 15% Max Life for a shield vs poison, burn and SMASH hits. Regrows."),
    **_branch("Might", [
        ("m1", "Strong Arm", "+8", {"dmg": 8}, "+8 Damage."),
        ("dslash", "Double Slash", "2x", {"dslash": 1},
         "Click a target twice quickly to slash twice. Once per wave. Lining up with Double Strike makes it 4x."),
        ("m2", "Brute Force", "20%", {"dmg_pct": 20}, "+20% Damage."),
        ("m5", "Titan Grip", "+50", {"dmg": 50}, "+50 Damage."),
        ("m3", "Bloodrage", "Rag", {"rage": .35}, "+35% damage while below half health."),
        ("m4", "Outnumbered", "3+", {"crowd": .35}, "+35% damage while 3 or more enemies are alive."),
        ("m6", "Executioner", "Exe", {"execute": .6}, "+60% damage to enemies below 30% health."),
        ("m7", "Colossus", "MAX", {"overkill": 1, "dmg_pct": 10},
         "CAPSTONE: +10% Damage. Leftover damage from a kill carries into another enemy.")]),
    **_branch("Guard", [
        ("g1", "Thick Skin", "Arm", {"armor": 5, "armor_pct": 12}, "+5 Armor and +12% Armor."),
        ("g3", "Shield Weave", "Wv", {"shield_eff": .25, "shield_pct": 20},
         "Shield 20% stronger and loses 25% less per hit."),
        ("g6", "Regrowth", "Rgn", {"regen": .02, "shield_regen": 1.0, "shield_wait": 1.5, "wave_heal": .15},
         "Heal 2% Life per second and 15% more between waves. Shield regrows sooner and 2x faster."),
        ("g2", "Iron Body", "HP", {"life_pct": 18, "shield_pct": 40, "wave_heal": .15},
         "+18% Max Life. Shield 40% stronger. Recover 15% Life between waves."),
        ("g4", "Thorns", "Thn", {"thorns": .5}, "Attackers take back 50% of the damage they deal you."),
        ("g7", "Undying", "Und", {"undying": .4}, "Once per battle, survive death: 40% Life, full shield."),
        ("g5", "Fireward", "Fw", {"burn_resist": .5}, "Burn lasts half as long."),
        ("g8", "Bulwark", "MAX", {"bulwark": 1, "shield_pct": 30},
         "CAPSTONE: Shield 30% stronger and now soaks plain hits too.")]),
    **_branch("Tempo", [
        ("t1", "Quick Hands", "Spd", {"aspd_pct": 10}, "+10% Attack Speed."),
        ("t2", "Double Strike", "x2", {"every": 3}, "Every 3rd attack hits twice."),
        ("t7", "Flurry", "x2+", {"flurry": 1, "aspd_pct": 8}, "+8% Attack Speed. Every 2nd attack hits twice."),
        ("t4", "Sweeping Edge", "Swp", {"neighbor": .25}, "Each hit also deals 25% to the nearest other enemy."),
        ("t5", "Cleave", "All", {"cleave": .6}, "Every 4th attack also hits all other enemies for 60%."),
        ("t3", "Opening Rush", "1st", {"opening": .6}, "+60% Attack Speed for the first 4 seconds of each wave."),
        ("t6", "Wide Cleave", "All+", {"crowd_cleave": .6}, "Cleave hits 60% harder while 3 or more enemies are alive."),
        ("t8", "Echo", "MAX", {"echo": 1, "aspd_pct": 6},
         "CAPSTONE: +6% Attack Speed. Double Slash (Might path) recharges when an enemy dies.")]),
    **_branch("Arcane", [
        ("a1", "Spark", "Mag", {"magic": 10, "magic_pct": 10}, "+10 Magic and +10% Magic."),
        ("a2", "Deep Focus", "Foc", {"magic_pct": 25}, "+25% Magic."),
        ("a6", "Fireball", "Fire", {"fireball": 5}, "Every 5 seconds, a fireball scorches all enemies."),
        ("a3", "Spellbreaker", "Brk", {"breaker": .6, "magic_pct": 10}, "+10% Magic. Magic hits healers even harder."),
        ("a5", "Thawing Touch", "Thw", {"pierce": 1}, "Your attacks ignore Rimed and Armored."),
        ("a4", "Chain Spark", "Arc", {"splash": .4}, "40% of your magic damage arcs to the other enemies."),
        ("a7", "Overload", "MAX", {"spellcrit": 1, "magic_pct": 15},
         "CAPSTONE: +15% Magic. Magic can crit and Fireball comes twice as often.")]),
    **_branch("Shadow", [
        ("s1", "Light Feet", "Agi", {"agility": 12, "agility_pct": 10}, "+12 Agility and +10% Agility."),
        ("s4", "Evasion", "Eva", {"dodge": .07}, "+7% dodge chance."),
        ("s5", "Shadow Step", "Stp", {"step": 2}, "Automatically dodge the first 2 attacks of each wave."),
        ("s3", "Riposte", "Rip", {"riposte": 1}, "When you dodge, strike back instantly."),
        ("s6", "Phantom", "Pha", {"phantom": 1.5}, "After a dodge, your next attack deals +150% damage."),
        ("s2", "Antivenom", "Ven", {"poison_resist": .5}, "Poison weakens you only half as much."),
        ("s7", "Whirlwind", "MAX", {"whirl": 1, "dodge": .05},
         "CAPSTONE: +5% dodge. Every dodge strikes ALL enemies.")]),
    **_branch("Divine", [
        ("d1", "Blessing", "Div", {"divinity": 12, "divinity_pct": 10}, "+12 Divinity and +10% Divinity."),
        ("d3", "Radiance", "Rad", {"radiance": .08}, "Heal 8% of Max Life whenever an enemy dies."),
        ("d4", "Leech", "Lch", {"leech": .03}, "Heal 3% of the damage your attacks deal."),
        ("d2", "Fortune", "Frt", {"scrap": .3}, "Scrapping gives 30% more forge progress."),
        ("d6", "Miracle", "Mir", {"loot": .3, "critx": .75}, "Crits deal x2.5 and you find 30% more loot."),
        ("d5", "Holy Smite", "Smt", {"smite": 1.2, "crit": 5}, "+5% Crit. Crits add holy damage equal to 120% of Damage."),
        ("d7", "Grace", "MAX", {"grace": 1, "life_pct": 10},
         "CAPSTONE: +10% Max Life. Healing past full refills your shield.")]),
    **_branch("Verdant", [
        ("v1", "Thornblade", "6x", {"v_power": 2}, "Verdant Strike hits for 6x instead of 4x."),
        ("v2", "Rootpiercer", "Prc", {"v_pierce": 1}, "The Strike pierces Rimed, Armored and brutes."),
        ("v3", "Wild Bloom", "All", {"v_all": .5}, "Every other enemy also takes 50% of the Strike.")]),
    **_branch("Ember", [
        ("e1", "Long Burn", "6s", {"e_time": 3}, "Ember Burst burns for 6 seconds."),
        ("e2", "Focus Flame", "Aim", {"e_focus": 3}, "Your target also takes a 3x blast."),
        ("e3", "White Heat", "+50", {"e_heat": .5}, "Ember Burst burns 50% hotter.")]),
    **_branch("Crystal", [
        ("c1", "Hard Crystal", "75%", {"c_block": .25}, "Crystal Defense blocks 75%."),
        ("c2", "Triple Facet", "x3", {"c_hits": 2}, "The crystal lasts for 3 attacks."),
        ("c3", "Mirror Prism", "Ref", {"c_reflect": .75}, "Blocked damage is partly thrown back at the attacker.")]),
}
CARD_W = 300
STORY_TIME = 4.5          # seconds a location's story stays up at battle start
KONAMI = [pygame.K_UP, pygame.K_UP, pygame.K_DOWN, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_b, pygame.K_a]
ADMIN_CODE = "turtle"     # typed on the title screen
VERDICT_RATIO = 2.2       # a gain or loss this many times the other decides an item comparison
FORGE_FIRST = [("items", "chest", "5 Chestplates"), ("orb", None, "A Dim Orb")]
FORGE_KINDS = {"skill": 30, "attr": 30, "items": 20, "cache": 12, "elixir": 8}   # how often each type comes up
FORGE_REWARDS = [  # kind, argument, label, weight within its type
    ("items", "weapon", "5 Weapons", 1), ("items", "shield", "5 Shields", 1),
    ("items", "chest", "5 Chestplates", 1), ("items", "gloves", "5 Gloves", 1),
    ("items", "ring", "5 Rings", 1), ("items", "amulet", "5 Amulets", 1),
    ("items", "orb", "5 Orbs", 1), ("items", "relic", "5 Relics", 1),
    ("attr", 5, "5 Attribute Points", 1), ("skill", 1, "1 Skill Point", 1),
    ("cache", None, "Royal Cache: 1 rare find", 1),
    ("elixir", "life_pct", "Elixir of Vigor: +4% Life forever", 1),
    ("elixir", "dmg_pct", "Elixir of Might: +4% Damage forever", 1),
    ("elixir", "armor_pct", "Elixir of Stone: +4% Armor forever", 1),
    ("elixir", "aspd_pct", "Elixir of Haste: +4% Speed forever", 1),
]
REGIONS = [  # name, sky top, sky low, ground, ground far, story
    ("Verdant March", (55, 75, 135), (120, 180, 210), (70, 135, 75), (45, 90, 62), "The first shard sleeps beneath the Thorn Lord's roots."),
    ("Ember Wastes", (80, 35, 60), (225, 120, 80), (150, 90, 60), (100, 55, 50), "Ash falls where the Tyrant hoards the second shard."),
    ("Frostveil", (35, 45, 95), (150, 185, 225), (200, 215, 230), (140, 165, 200), "The Queen keeps the last shard frozen to her brow."),
    ("Ascended Plane", (20, 8, 45), (130, 90, 170), (110, 90, 150), (60, 45, 100), "The crown is whole. A final throne waits above the sky."),
]
# id: name, region, map position, enemy power multiplier, item level, required node, waves
NODES = [
    ('Training Yard', 0, (45, 150), 0.7, 1, None, [['slime'], ['slime', 'slime']]),
    ('Mossy Gate', 0, (115, 110), 1.75, 2, None, [['slime', 'shroom'], ['wolf', 'wolf', 'wolf'], ['boar', 'slime']]),
    ('Wolf Run', 0, (190, 150), 3.2, 3, 1, [['wolf', 'spider'], ['wolf', 'boar', 'spider'], ['wolf', 'shaman', 'wolf']]),
    ('Bog Hollow', 0, (265, 105), 6.2, 4, 2, [['shroom', 'shaman'], ['spider', 'slime', 'spider', '+poison'], ['treant', 'shaman']]),
    ('Ogre Bridge', 0, (350, 140), 8.8, 5, 3, [['ogre'], ['boar', 'ogre', 'spider', '+poison'], ['ogre', 'shaman', 'treant']]),
    ('Thorn Throne', 0, (435, 100), 15.5, 6, 4, [['wolf', 'shaman', 'spider', 'spider', '+poison', '+poison'], ['thornlord:poison']]),
    ('Cinder Pass', 1, (550, 140), 29, 7, 5, [['magma', 'imp'], ['hound', 'hound', 'hound', '+burn'], ['golem', 'scorpion', '+poison']]),
    ('Ash Chapel', 1, (627, 95), 34, 8, 6, [['cultist', 'magma', '+burn'], ['imp', 'cultist', 'scorpion', '+poison'], ['cultist', 'golem', 'imp', '+burn']]),
    ('Slag Run', 1, (704, 108), 39, 9, 7, [['magma', 'magma', 'imp'], ['hound', 'scorpion', 'imp', '+burn', '+poison'], ['golem', 'imp', 'magma', '+burn']]),
    ('Lava Ford', 1, (781, 150), 45, 10, 8, [['scorpion', 'scorpion', 'magma', '+poison'], ['golem', 'hound', '+burn'], ['golem', 'cultist', 'imp', 'imp', '+burn']]),
    ("Smelter's Row", 1, (858, 100), 50, 11, 9, [['cultist', 'golem', 'magma', '+burn'], ['scorpion', 'hound', 'hound', '+poison', '+burn'], ['golem', 'cultist', 'scorpion', 'imp', '+burn']]),
    ('Obsidian Gate', 1, (935, 112), 55, 12, 10, [['hound', 'imp', 'scorpion', '+poison', '+burn'], ['golem', 'cultist', 'magma', '+burn'], ['scorpion', 'golem', 'cultist', 'imp', '+poison', '+burn']]),
    ("Tyrant's Forge", 1, (1012, 126), 77, 13, 11, [['hound', 'cultist', 'scorpion', '+burn', '+poison'], ['tyrant:burn']]),
    ('White Road', 2, (1134, 110), 82, 14, 12, [['crystal', 'beetle', '+rimed'], ['snow', 'snow', 'witch', '+poison'], ['yeti', 'wisp', '+burn']]),
    ('Glass Lake', 2, (1212, 150), 96, 15, 13, [['witch', 'crystal', '+rimed'], ['snow', 'witch', 'wisp', '+burn', '+poison'], ['witch', 'yeti', 'beetle', '+rimed']]),
    ('Howling Peak', 2, (1290, 95), 108, 16, 14, [['beetle', 'wisp', 'beetle', '+rimed', '+burn'], ['yeti', 'witch', '+poison'], ['yeti', 'witch', 'snow', 'wisp', '+burn', '+poison']]),
    ('Icicle Hollow', 2, (1368, 145), 122, 17, 15, [['crystal', 'snow', 'beetle', '+rimed'], ['witch', 'wisp', 'snow', '+burn', '+poison'], ['yeti', 'beetle', 'crystal', 'witch', '+rimed']]),
    ('Rime Keep', 2, (1446, 112), 145, 18, 16, [['crystal', 'witch', 'wisp', '+rimed', '+burn'], ['yeti', 'witch', '+poison'], ['yeti', 'witch', 'beetle', 'snow', 'wisp', '+poison', '+rimed', '+burn']]),
    ('Frozen Court', 2, (1524, 120), 203, 19, 17, [['snow', 'witch', 'wisp', '+poison', '+burn'], ['queen:rimed', 'witch:poison', 'wisp:burn']]),
    ('Starlit Stair', 3, (1705, 120), 186, 20, 18, [['knight', 'seraph'], ['knight', 'seraph', 'knight', '+burn'], ['knight', 'knight', 'seraph', 'seraph', '+burn']]),
    ('The Sky Throne', 3, (1835, 85), 200, 22, 19, [['warden_thorn'], ['warden_ember'], ['warden_frost'], ['monarch', 'guard_thorn', 'guard_ember', 'guard_frost']]),
    ('The Black Hole', 3, (2000, 112), 0, 22, 20, [['slime']]),   # the post-game hub; never fought as a normal level
]
HOLE_NODE = 21
SHARD_NODES = {5: 0, 12: 1, 18: 2}   # node id -> crown shard
SHARD_COLORS = [(80, 220, 120), (240, 90, 60), (110, 180, 255)]
FINAL_NODE = 20
FIRST_SKY = 19                  # the first location of the Ascension
MAP_W = 2070            # the map's real width (the black hole sits past the Sky Throne)
BASE_W = 1950           # the original width: scatter and starfields keep using it so the old map doesn't change
RAINBOW = (1, 2, 3)      # marks the colour that cycles; only offered once the game has been beaten


def rainbow_color(offset=0):
    hue = pygame.Color(0)
    hue.hsva = ((int(pygame.time.get_ticks() / 150) + offset) % 24 * 15, 70, 100, 100)
    return hue.r, hue.g, hue.b
LOOK_OPTIONS = {  # label: list of (name, colour); first six fill the left column. Add new entries at the end.
    "Hair Style": [(n, None) for n in ("Short", "Long", "Ponytail", "Spiky", "Mohawk", "Bun", "Bald")],
    "Hair": [("Brown", (110, 70, 40)), ("Black", (40, 32, 40)), ("Blond", (235, 200, 100)),
             ("Red", (180, 65, 40)), ("White", (225, 225, 230)), ("Blue", (70, 100, 190)),
             ("Pink", (240, 125, 180)), ("Green", (80, 165, 90)), ("Purple", (140, 85, 185)), ("Silver", (165, 175, 190))],
    "Skin": [("Peach", None), ("Fair", (250, 220, 196)), ("Tan", (214, 164, 118)), ("Bronze", (180, 124, 82)),
             ("Brown", (138, 92, 62)), ("Deep", (94, 62, 46)), ("Moss", (140, 180, 110)), ("Frost", (170, 205, 235))],
    "Eyes": [("Dark", None), ("Brown", (150, 85, 35)), ("Blue", (50, 120, 240)), ("Green", (30, 165, 75)),
             ("Amber", (240, 160, 20)), ("Violet", (160, 70, 220)), ("Red", (230, 40, 50))],
    "Hat": [(n, None) for n in ("None", "Cap", "Hood", "Wizard", "Straw", "Bandana", "Horned Helm", "Circlet",
                                "Top Hat", "Flower", "Leafy Afro", "Feather", "Cosmic Hood")],
    "Hat Color": [("Red", (190, 55, 60)), ("Green", (65, 140, 75)), ("Blue", (60, 95, 180)),
                  ("Purple", (125, 70, 160)), ("Black", (50, 45, 60)), ("Tan", (200, 170, 105)),
                  ("White", (225, 220, 215)), ("Pink", (225, 110, 160)), ("Gold", (230, 185, 55))],
    "Shirt": [("Red", (170, 55, 60)), ("Green", (70, 130, 80)), ("Blue", (65, 100, 175)),
              ("Purple", (120, 75, 150)), ("White", (215, 210, 200)), ("Black", (60, 55, 70)),
              ("Orange", (215, 120, 45)), ("Teal", (45, 135, 135)), ("Pink", (215, 105, 150)), ("Yellow", (220, 185, 60)),
              ("Fur Coat", (238, 236, 232))],
    "Pants": [("Brown", (105, 75, 50)), ("Gray", (100, 100, 115)), ("Blue", (50, 70, 125)),
              ("Black", (45, 40, 52)), ("Green", (65, 95, 60)), ("Tan", (170, 145, 100)),
              ("Red", (130, 45, 50)), ("Purple", (90, 60, 120)), ("White", (200, 196, 188))],
    "Boots": [("Leather", (80, 52, 40)), ("Black", (42, 36, 46)), ("Tan", (165, 125, 80)), ("Red", (145, 45, 45)),
              ("Blue", (50, 75, 140)), ("Gray", (125, 125, 140)), ("Gold", (200, 155, 50))],
    "Accessory": [(n, None) for n in ("None", "Cape", "Scarf", "Backpack", "Volcano Pack", "Ice Scarf", "Cosmic Cape")],
    "Accessory Color": [("Red", (190, 50, 60)), ("Blue", (55, 90, 180)), ("Green", (55, 130, 75)),
                        ("Purple", (115, 60, 155)), ("Black", (48, 42, 58)), ("White", (225, 222, 218)),
                        ("Gold", (225, 175, 50)), ("Pink", (230, 105, 165)), ("Brown", (130, 88, 52))],
    "Favorite": [("Green", (60, 230, 100)), ("Red", (245, 65, 75)), ("Blue", (70, 150, 255)),
                 ("Purple", (190, 90, 255)), ("Gold", (255, 205, 55)), ("Pink", (255, 115, 190)), ("Cyan", (70, 235, 235)),
                 ("Orange", (255, 140, 40)), ("White", (240, 245, 255)), ("Rainbow", RAINBOW)],
}
COSMETIC_LOCK = {  # (option, name): earned? Boss looks come from defeating that boss; the rest are secrets found on the map.
    ("Hat", "Leafy Afro"): lambda h: 5 in h.cleared, ("Accessory", "Volcano Pack"): lambda h: 12 in h.cleared,
    ("Accessory", "Ice Scarf"): lambda h: 18 in h.cleared, ("Accessory", "Cosmic Cape"): lambda h: FINAL_NODE in h.cleared,
    ("Hat", "Cosmic Hood"): lambda h: FINAL_NODE in h.cleared, ("Hat", "Feather"): lambda h: "feather" in h.seen,
    ("Shirt", "Fur Coat"): lambda h: "furcoat" in h.seen,
}
BOSS_LOOKS = ("Leafy Afro", "Volcano Pack", "Ice Scarf", "Cosmic Cape", "Cosmic Hood")
TRAINER_TIPS = ["Retreat and come back stronger. Nobody is keeping score.", "The Forge rewards patience. Keep hammering.",
                "A skill hidden behind a lock appears once you learn the one beside it.", "Your shield refills every wave. Guard skills do the healing now.",
                "Dodge builds can ignore half a boss's routine.", "Percent bonuses scale with your totals. Compare before you scrap.",
                "Divinity makes loot better, not only more common.", "Auto next saves clicks, not lives. Keep an eye on it.",
                "Poison and burn ignore armor. A shield soaks them."]
TRAINER_HINTS = {"rabbitfoot": "Rabbits are fast, but a little luck rubs off on whoever catches one.",
                 "feather": "The birds up north dropped something once. A feather, I think.",
                 "furcoat": "Frostveil wolves get lonely. Maybe howl back at them.",
                 "dummy": "I have pounded on those dummies for years. Try about twenty hits.",
                 "bell": "That chapel bell hasn't rung since the ash began to fall."}


def look_ok(hero, name, j, opt, beaten):
    if opt[1] == RAINBOW and not beaten:
        return False
    cond = COSMETIC_LOCK.get((name, opt[0]))
    return cond is None or bool(cond(hero))


def rabbit_foot():
    return {"uid": random.getrandbits(40), "slot": "relic", "kind": "Foot", "ilvl": 4, "rarity": 2, "special": True,
            "name": "Rabbit's Foot", "stats": {"divinity": stat_value("divinity", 4, RARITIES[2][2], .9)}}


def nes_ring():
    return {"uid": random.getrandbits(40), "slot": "ring", "kind": "Controller", "ilvl": 1, "rarity": 0, "special": True,
            "name": "NES Controller Ring", "stats": {"agility": 1}}


def place_text(n, hero=None):
    text = PLACES[n]
    if n == 15 and hero is not None and hero.look.get("Hat", 0):      # easter egg: a hat is on the line
        text = text.replace("your gear", "your hat")
    return text


INTRO = ["Train in the yard!"]
ENDING = ["The Hollow Monarch vaporizes.", "His cruel reign concludes.", "Earth grows calm.",
          "The Triune Crown is yours.", "", "THE END  -  thanks for playing"]
SCENE_SPEED = 48                  # cutscene letters per second
SPEAKERS = {"Narrator": (255, 225, 140), "You": (150, 220, 255), "Hollow Monarch": (205, 150, 255),
            "Thorn Lord": (130, 220, 120), "Ember Tyrant": (255, 140, 90), "Frost Queen": (170, 220, 255)}
CUTSCENES = {  # id: (backdrop region, centre picture, [(speaker, line), ...])
    "intro": (3, "shatter", [
        ("Narrator", "Once, there was a time before chaos. The Hollow Monarch ruled a dimension above the clouds, where no mortal had been."),
        ("Hollow Monarch", "Too much peace distills my existence. I find no enjoyment in this state."),
        ("Narrator", "In his anger the deity shattered his Triune Crown, the three components fractured and fell to earth."),
        ("Narrator", "Their power took root in the land. Where each shard fell a great power followed."),
        ("Narrator", "Any lifeform that came in touch with the shards power fell into a trance of rage."),
        ("Narrator", "But there was one who was seemingly unphased.")]),
    "shard0": (0, "shard", [
        ("Thorn Lord", "My leaves... I'm returning to the dirt."),
        ("Narrator", "You break The Verdant Shard free. Around you snarling creatures blink, as if waking."),
        ("You", "A faint hum comes from the shard. I'm walking without even trying to move my feet!"),
        ("Hollow Monarch", "Amusing. A mortal that can wield a fraction of my power."),
        ("Narrator", "Over the green horizon, ash is falling. The heat distorts the sky above it.")]),
    "shard1": (1, "shard", [
        ("Ember Tyrant", "My shard! I feel... cold..."),
        ("Narrator", "The Ember Shard jumps towards its counterpart. The two encircle each other."),
        ("Hollow Monarch", "Throughout ascension and earth, he alone might be the honored one."),
        ("You", "I hear a whisper from the north. I feel like I can see with my eyes shut."),
        ("Narrator", "Over the stone wall lies Frostveil, where the last shard calls out to you.")]),
    "shard2": (2, "crown", [
        ("Frost Queen", "My crown. What is this feeling. I'm... Melting..."),
        ("Narrator", "The Shards reunite. They spin, faster, and faster still."),
        ("Narrator", "A bright flash of light. You shoot into the sky above."),
        ("You", "Woah! I hope you guys know what you're doing.")]),
    "ascension": (3, "summon", [
        ("Narrator", "You have ascended to a higher plane of existence."),
        ("Hollow Monarch", "I'm impressed. You've managed to experience my realm without collapsing beneath the weight of its perception."),
        ("Narrator", "He draws a finger. The Shards zip toward his crown. You reach out for them as well."),
        ("You", "I'll stop you!"),
        ("Hollow Monarch", "Wardens! Remind our guest whose domain this is.")]),
}
PLACES = [  # one entry per map location, shown in its panel and as a battle begins
    "A journey of a thousand miles starts with a single step. And three slimes.",
    "A once treasured welcome swallowed by moss. It now serves as a warning.",
    "The wolves used to hide in the forest. They're a lot less shy under the green light.",
    "Waters fit for a family of ogres. Did that tree just blink?!",
    "An ogre finds shelter here. He isn't much of the riddle type.",
    "The green light of the Verdant Shard shines through the vines. They slither like snakes as you approach.",
    "A narrow cut between black cliffs. Soot and cinder fills the air.",
    "The chimney smokes throughout the day. The pews replaced by hardened rock.",
    "Molten lava drips over the edge. Creatures emerge from the bubbling glow.",
    "Igneous stones form a dangerous path. Look before you hop, and hop quick.",
    "The large smelters run independent of an operator, though their compartments are quite lively.",
    "Two volcanic monoliths mark the Tyrant's abode. Neither allow visitors to leave.",
    "Rocks rattle along the barren ground as the Tyrant emerges from the heat. Red light illuminates the cracks beneath your feet.",
    "The only known path is marked by lantern light. Something keeps snuffing them out.",
    "The lake is crystal clear. Literally.",
    "The wind washes over the mountaintop. Hold on to your gear.",
    "The cave entrance is riddled with frozen daggers. Keep an eye overhead.",
    "A keep sealed in frost. Its guards swore to protect the Queen long before they froze.",
    "Ice reaches from the earth for the frozen shard. Skate away, or bring a nice coat.",
    "A solid vapor lines the way up to the palace. Nothing but emptiness exists below.",
    "Higher than any mortal has ever reached the Hollow Monarch sits on his throne, awaiting his begotten shards.",
    "Where the sky ends, something older begins. Come and go as you please.",
]
LORE = {  # one line per enemy, shown when you hover it
    "slime": "Harmless puddles before the green light.", "shroom": "Still delicious on pizza.",
    "wolf": "Not a nice doggy.", "spider": "Knits in their free time.",
    "boar": "Has a meerkat companion.", "shaman": "Makes a fantastic cup of tea.",
    "ogre": "Has tried to eat the shard.", "treant": "Despises squirrels.",
    "thornlord": "Once a small sapling near the Verdant Shards area of impact.",
    "magma": "A hot-headed glop from a geyser.", "imp": "Plays with unassuming victims near the lava.",
    "scorpion": "Their tails are sharper than they look.", "hound": "Doesn't respond to stop, drop, or roll.",
    "cultist": "One look at the shard and they spoke in tongues.", "golem": "Indistinguishable from a boulder.",
    "tyrant": "A volcano on legs fueled by the Ember Shard. Not a fan of non-smoking establishments.",
    "crystal": "Unbelievably jealous.", "snow": "A sly and cunning animal. jk it's a normal fox.",
    "wisp": "Are you familiar with icy-hot?", "beetle": "Harder than a basalt golem.",
    "witch": "Their presence brings a chill to your spine. Their arcane energy is far beyond human comprehension.", "yeti": "A group favorite for drinks.",
    "queen": "The see-through personification of cold brought to life by the Arctic Shard.",
    "knight": "An ascended soul inhabiting impenetrable armor.", "seraph": "Once a soul at rest now bringing life to the ascended.",
    "monarch": "The King of the Ascended Realm. Surprisingly easy to piss off for a cosmic deity.",
    "guard_thorn": "A thorn picked from the Warden's side.",
    "guard_ember": "Ash from the Warden's back.", "guard_frost": "A shattered piece of the Warden.",
    "warden_thorn": "Formed from the essence of nature itself.", "warden_ember": "Forged by the concept of heat.",
    "warden_frost": "Crystalized from the absence of heat.",
    "squire_thorn": "Formed from the essence of nature itself.", "squire_ember": "Forged by the concept of heat.",
    "squire_frost": "Crystalized from the absence of heat.",
}
DEEP_LORE = {  # unlocked after enough kills; first drafts inferred from the one-liners above, ready to be rewritten
    "slime": "Born where the Verdant Shard's light pooled in the grass. They only want to be warm, and to be left alone.",
    "shroom": "Spore Caps drink the shard's glow through their roots. Their taste is famous. So is the headache after.",
    "wolf": "Pack Wolves ruled the March long before the shard fell. The rage hunts with them now, and they have forgotten how to be tamed.",
    "spider": "Thicket Spiders spin until half the forest wears their work. They only bite when the knitting is interrupted.",
    "boar": "Bristle Boars charge anything that moves. Each carries a small meerkat that seems to know exactly where to point.",
    "shaman": "Bog Shamans brew steaming tea to mend their kin. The recipe is a secret. The aftertaste is not.",
    "ogre": "Ogre Brutes once guarded the bridge for tolls. Since the shard fell they have tried to eat it, and have been angrier ever since.",
    "treant": "Gnarled Treants have stood in the March for centuries. They despise squirrels and are said to love nothing else.",
    "thornlord": "A sapling grew where the first shard landed, and the Verdant Shard answered it. Somewhere inside, it still remembers being small.",
    "magma": "A glop of living stone from the geysers of Cinder Pass. It cools, forgets itself, and boils over again.",
    "imp": "Imps lure travelers toward the lava with laughter. The joke rarely ends well for the traveler.",
    "scorpion": "The wastes' scorpions bury themselves in the ash and wait for warm footsteps. Their tails are sharper than they look.",
    "hound": "Ash Hounds burn day and night and never learned to stop, drop or roll. Only the cold of Frostveil frightens them.",
    "cultist": "The Ash Chapel's congregation looked once upon the Ember Shard and spoke in tongues. The bell has not rung since.",
    "golem": "Basalt Golems stand so still that travelers mistake them for boulders. They would rather you kept doing so.",
    "tyrant": "A volcano on legs, stoked by the Ember Shard. Smoke is how he says hello, and why he dislikes smoke-free buildings.",
    "crystal": "Crystal Sentinels grew in Frostveil's glass lakes. They are jealous of anything that shines brighter than they do.",
    "snow": "Sly, cunning, a trickster of the white road, or so the stories say. In truth it is simply a fox, which is plenty cunning.",
    "wisp": "Frost Wisps are flame and ice at once. Nobody has finished arguing over which half is in charge.",
    "beetle": "Frost Beetles shrug off blades. Some say their shells are harder than basalt golems. The golems disagree, quietly.",
    "witch": "The witches of the Frozen Court wield arcane power far past human comprehension. A chill reaches your spine before any spell does.",
    "yeti": "Yetis keep the Howling Peak taverns lively. A group favorite for drinks, and a poor choice for arm wrestling.",
    "queen": "The Frost Queen is the Arctic Shard in person: see-through, regal and cold as an absence. She hates being looked through.",
    "knight": "Ascended souls in impenetrable armor, walking the Starlit Stair. Nothing is left inside but the oath.",
    "seraph": "A soul once at rest, now bringing life back to the ascended. Their song was a gift before the Monarch bent it into a leash.",
    "monarch": "King of the Ascended Realm and a cosmic deity. He shattered his own crown out of boredom, and angers easily at anyone who is not.",
    "guard_thorn": "A thorn plucked from the Warden's side. It carries the Warden's will and none of its patience.",
    "guard_ember": "Ash from the Warden's back. It still smolders at the memory of the Ember Shard.",
    "guard_frost": "A shattered piece of the Warden. Every fragment remembers being whole and wants to be again.",
    "warden_thorn": "The Verdant Warden, formed from the essence of nature itself. The living will of the March, posted at the Sky Throne.",
    "warden_ember": "The Ember Warden, forged by the concept of heat. It has no mind but the flame and no wish but more of it.",
    "warden_frost": "The Frost Warden, crystallized from the absence of heat. The quiet that follows a fire going out.",
    "squire_thorn": "A lesser echo of the Thorn Warden, shaped by nature and bound to the Monarch's will.",
    "squire_ember": "A lesser echo of the Ember Warden. Hot-tempered, eager and not yet forged.",
    "squire_frost": "A lesser echo of the Frost Warden. Cold, patient and not yet crystallized.",
}
ACHIEVEMENTS = [  # id, name, description, stat, goal, reward (points = attribute, skill = skill points, scrap = forge bar)
    ("first_win", "First Steps", "Win a battle.", "wins", 1, ("points", 2)),
    ("kills100", "Pest Control", "Defeat 100 enemies.", "kills", 100, ("points", 3)),
    ("kills1000", "Monster Masher", "Defeat 1,000 enemies.", "kills", 1000, ("skill", 2)),
    ("lvl10", "Rising Star", "Reach level 10.", "level", 10, ("points", 3)),
    ("lvl25", "Seasoned", "Reach level 25.", "level", 25, ("skill", 2)),
    ("skills10", "Student of the Crown", "Learn 10 skills.", "skills", 10, ("scrap", 100)),
    ("shard1", "Shard Seeker", "Claim a crown shard.", "shards", 1, ("skill", 1)),
    ("crown", "Triune Crown", "Claim all three crown shards.", "shards", 3, ("points", 5)),
    ("trail", "Trailblazer", "Clear 10 levels.", "cleared", 10, ("points", 3)),
    ("ending", "Crownbearer", "Defeat the Hollow Monarch.", "ending", 1, ("skill", 3)),
    ("epic", "Fancy Find", "Find an Epic item.", "best", 3, ("scrap", 150)),
    ("royal", "Fit for a King", "Find a Royal item.", "best", 4, ("points", 4)),
    ("recycler", "Recycler", "Scrap 50 items.", "scrapped", 50, ("scrap", 120)),
    ("forge10", "Forge Hand", "Claim 10 forge rewards.", "fills", 10, ("points", 3)),
    ("deaths", "Humble Pie", "Be defeated 10 times.", "deaths", 10, ("points", 2)),
    ("dummy", "Sparring Partner", "Hit the Training Yard dummies 20 times.", "dummy_hits", 20, ("scrap", 25)),
    ("bell", "Ringing Faith", "Ring the Ash Chapel bell.", "bell_rings", 1, ("scrap", 25)),
    ("close", "Close Call", "Win a battle with under 10% life left.", "close", 1, ("skill", 1)),
    ("auto", "Set and Forget", "Win 10 battles on auto replay.", "auto_wins", 10, ("points", 3)),
    ("swift", "Swift Justice", "With every other achievement earned, beat the Hollow Monarch in under 10 seconds of fighting.",
     "swift", 1, ("gear", 1)),      # secret: only appears once the others are done
]
ACH_HINTS = {"first_win": "Get things going.", "kills100": "Keep it one hundred.", "kills1000": "A lot of blood.",
             "lvl10": "Grow.", "lvl25": "Grow more.", "skills10": "Study.", "shard1": "Something shiny waits.",
             "crown": "Three of a kind.", "trail": "Keep walking.", "ending": "Every tale ends.", "epic": "Luck of the draw.",
             "royal": "Better luck.", "recycler": "Waste not.", "forge10": "Hammer time.", "deaths": "Everyone dies every once in a while.",
             "close": "Edge death.", "auto": "Let it run.", "swift": "Make quick work of the Monarch."}
HIDDEN_ACH = {"dummy", "bell"}          # secret: never shown (not even as a lock) until earned, and not needed for Swift Justice
REWARD_NAMES = {"points": "attribute point", "skill": "skill point", "scrap": "scrap"}


def achv_value(h, stat):
    c = h.counts
    return {"level": h.level, "skills": len(h.skills), "shards": len(h.shards), "cleared": len(h.cleared),
            "fills": h.fills, "ending": int("ending" in h.seen)}.get(stat, c.get(stat, 0))


def reward_text(reward):
    n = reward[1]
    if reward[0] == "gear":
        return "Prismatic gear"
    return f"+{n} scrap" if reward[0] == "scrap" else f"+{n} {REWARD_NAMES[reward[0]]}{'s' if n > 1 else ''}"


REMATCH = {  # greeting once a boss has already lost its jewel to you
    "thornlord": "You again? There's nothing left up here to prune!",
    "tyrant": "I'm still hot as ever. Round two!",
    "queen": "Back so soon? I was just enjoying the quiet.",
    "monarch": "You can never relinquish my form!",
}
FLAVOR = {  # a line on Epic and better items
    "weapon": ["It hums when a shard is near.", "Pointy end toward the problem."],
    "shield": ["Has opinions about being hit.", "Dented once. Never again."],
    "chest": ["Tailored for dramatic entrances.", "Test my chin."],
    "gloves": ["High-five at your own risk.", "Huss huss."],
    "ring": ["Fits whichever finger it likes.", "A small circle of good luck."],
    "amulet": ["Warm, like someone just wore it.", "It blinks when you aren't looking."],
    "relic": ["Nobody remembers what it was for.", "Older than the Monarch's grudge."],
    "orb": ["Contains a spirit.", "Please do not shake."],
}

# ===================== PIXEL ART =====================
PAL = {"k": (20, 16, 28), "g": (92, 180, 90), "G": (52, 118, 70), "w": (240, 240, 230),
       "s": (150, 155, 170), "S": (90, 94, 115), "b": (150, 100, 60), "B": (95, 62, 45),
       "r": (200, 60, 60), "y": (250, 205, 70), "p": (140, 90, 180),
       "P": (85, 55, 120), "f": (232, 180, 140), "o": (170, 140, 90)}
TURTLE_STARS = {                  # a few stars per letter, on a loose grid
    "T": [(0, 0), (1, 0), (2, 0), (3, 0), (1.5, 2), (1.5, 4)],
    "U": [(0, 0), (0, 3), (1.5, 4), (3, 3), (3, 0)],
    "R": [(0, 0), (0, 2), (0, 4), (1.5, 0), (3, 1), (1.5, 2), (3, 4)],
    "L": [(0, 0), (0, 2), (0, 4), (1.5, 4), (3, 4)],
    "E": [(0, 0), (0, 2), (0, 4), (1.5, 0), (3, 0), (1.5, 2), (2.5, 4)],
}
TURTLE_GLYPHS = {"T": "111 010 010 010 010", "U": "101 101 101 101 111", "R": "110 101 110 101 101",
                 "L": "100 100 100 100 111", "E": "111 100 110 100 111"}
GLYPHS = {
    "T": "11111 00100 00100 00100 00100 00100 00100", "H": "10001 10001 10001 11111 10001 10001 10001",
    "E": "11111 10000 10000 11110 10000 10000 11111", "R": "11110 10001 10001 11110 10100 10010 10001",
    "I": "11111 00100 00100 00100 00100 00100 11111", "U": "10001 10001 10001 10001 10001 10001 01110",
    "N": "10001 11001 11001 10101 10011 10011 10001", "C": "01111 10000 10000 10000 10000 10000 01111",
    "O": "01110 10001 10001 10001 10001 10001 01110", "W": "10001 10001 10001 10101 10101 11011 10001",
}
_cache = {}                # map, backdrops and other expensive one-off art
_sprites = {}              # hero and item icons: safe to clear at any time
_frames = {}               # latest animated boss frame per slot


def shade(c, d):
    return tuple(max(0, min(255, v + d)) for v in c)


def outline(s, flash=False):
    mask = pygame.mask.from_surface(s)
    out = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    edge = mask.to_surface(setcolor=PAL["k"], unsetcolor=(0, 0, 0, 0))
    for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        out.blit(edge, d)
    out.blit(s, (0, 0))
    if flash:
        out = pygame.mask.from_surface(out).to_surface(setcolor=(255, 255, 255), unsetcolor=(0, 0, 0, 0))
    return out


def dim(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c[:3])


def draw_model(art, atk=False):
    """One small procedural pixel model per enemy, facing left. Swap for sprite sheets here."""
    boss = art in ("thornlord", "tyrant", "queen", "monarch")
    s = pygame.Surface((42, 38) if boss else (24, 20), pygame.SRCALPHA)

    def R(c, x, y, w=1, h=1): pygame.draw.rect(s, c, (x, y, w, h))
    def E(c, x, y, w, h): pygame.draw.ellipse(s, c, (x, y, w, h))
    def P(c, *pts): pygame.draw.polygon(s, c, pts)
    def L(c, a, b, w=1): pygame.draw.line(s, c, a, b, w)
    def eyes(c, x, y, gap=4, size=2):
        R(c, x, y, size, size)
        R(c, x + gap, y, size, size)
    white, black, gold = (245, 245, 235), PAL["k"], (250, 205, 70)
    if art in ("slime", "magma"):
        a, b, hi = ((92, 180, 90), (52, 118, 70), (180, 240, 150)) if art == "slime" else ((240, 120, 40), (150, 45, 30), (255, 220, 90))
        E(b, 2, 6, 20, 13); E(a, 3, 6, 17, 11); R(hi, 6, 8, 4, 2); eyes(black, 7, 11, 6)
        R(black, 10, 15, 4, 1)
        if art == "magma":
            P(a, (8, 7), (11, 1), (13, 7)); R(hi, 15, 12, 3, 1); R(hi, 5, 15, 2, 1)
        else:
            L((60, 140, 60), (13, 6), (16, 2)); E((150, 220, 90), 15, 0, 5, 3)
    elif art == "shroom":
        R((225, 205, 170), 7, 10, 10, 8); R((190, 165, 130), 14, 10, 3, 8)
        E((190, 55, 60), 1, 1, 22, 13); R((0, 0, 0, 0), 0, 11, 24, 3); R((120, 35, 50), 2, 9, 20, 2)
        for x, y in ((5, 4), (12, 2), (17, 6), (9, 7)): R(white, x, y, 3, 2)
        eyes(black, 8, 12); R((120, 80, 60), 6, 18, 4, 2); R((120, 80, 60), 14, 18, 4, 2)
    elif art in ("wolf", "hound", "fox"):
        a, b, eye = {"wolf": ((150, 155, 170), (90, 94, 115), (230, 70, 70)),
                     "hound": ((150, 60, 50), (85, 32, 38), (255, 220, 60)),
                     "fox": ((228, 238, 248), (140, 170, 210), (60, 130, 255))}[art]
        hi, belly = dim(a, 1.25), dim(a, 1.35)
        if art == "wolf":
            P(b, (18, 9), (23, 4), (23, 8), (21, 13)); L(a, (19, 9), (22, 5))                    # bushy tail
        P(b, (8, 7), (10, 3), (12, 7), (14, 3), (16, 7), (18, 4), (19, 9))                    # raised back fur
        E(a, 6, 6, 15, 9); E(b, 16, 8, 6, 7); E(belly, 8, 12, 9, 3)                            # torso, haunch, belly
        L(hi, (9, 7), (15, 6)); L(b, (15, 9), (19, 12)); L(b, (17, 8), (19, 10))                 # back light, fur lines
        P(b, (5, 6), (9, 5), (10, 11), (6, 12)); P(a, (4, 7), (9, 6), (9, 11), (5, 12))            # neck ruff and head
        P(a, (0, 9), (4, 7), (7, 9), (6, 11), (1, 11)); R(hi, 3, 8, 3, 1)                       # muzzle
        R(black, 0, 9, 2, 2); R(b, 4, 7, 3, 1)                                                  # nose, brow
        for x, c in ((5, b), (8, a)):
            P(c, (x, 6), (x + 1, 1), (x + 4 - (x > 6), 5)); R((205, 125, 140), x + 1, 3, 1, 2)    # ears
        R(eye, 5, 8, 2, 1)
        if atk:
            R((255, 235, 235), 5, 8, 2, 1)
            P((150, 28, 45), (1, 11), (7, 10), (7, 12), (2, 15))                                 # open mouth
            P(b, (1, 14), (7, 12), (6, 16), (2, 16)); R((232, 104, 116), 3, 13, 3, 1)             # lower jaw, tongue
            for x, y in ((2, 11), (5, 10), (2, 14), (5, 13)):
                R(white, x, y, 1, 2)                                                            # fangs
        else:
            P(b, (1, 11), (7, 11), (6, 13), (2, 13)); R(white, 2, 11, 1, 2); R(white, 5, 11, 1, 2)
        for x, c in ((7, a), (10, b), (16, a), (19, b)):
            R(c, x, 14, 2, 5); R(dim(c, .8), x, 17, 2, 1); R(white if c is a else hi, x, 18, 2, 1)  # legs and paws
        if art == "hound":
            for x in (9, 12, 15): P((255, 150, 40), (x, 8), (x + 2, 2), (x + 4, 8)); R((255, 230, 90), x + 2, 5, 1, 3)
            P((255, 150, 40), (19, 10), (23, 3), (22, 11))
        if art == "fox":
            E(a, 16, 3, 8, 10); R(b, 19, 3, 4, 3)
            for x in (11, 14): P((150, 220, 255), (x, 8), (x + 1, 4), (x + 3, 8))
    elif art == "spider":
        for dx in (2, 5, 17, 20):
            L((55, 40, 60), (12, 11), (dx, 6), 1); L((55, 40, 60), (dx, 6), (dx - 2 if dx < 12 else dx + 2, 18), 2)
        E((85, 55, 100), 9, 5, 13, 12); E((60, 40, 75), 4, 9, 10, 9); P((200, 230, 80), (14, 7), (17, 10), (14, 13), (12, 10))
        for x, y in ((5, 11), (8, 11), (6, 14), (9, 14)): R((255, 70, 70), x, y, 2, 1)
        R(white, 5, 17, 1, 2); R(white, 9, 17, 1, 2)
    elif art == "boar":
        E((130, 85, 60), 5, 5, 17, 12); E((105, 65, 50), 1, 8, 10, 9); R((215, 150, 130), 0, 12, 3, 4)
        for x in range(8, 20, 3): P((70, 40, 35), (x, 7), (x + 1, 2), (x + 3, 7))
        P(white, (3, 15), (2, 10), (5, 15)); R((255, 220, 80), 5, 10, 2, 1); P((105, 65, 50), (7, 9), (9, 5), (11, 9))
        for x in (6, 10, 15, 19): R((80, 50, 40), x, 15, 2, 5)
    elif art in ("shaman", "cultist", "witch"):
        a, b, eye = {"shaman": ((110, 130, 75), (70, 85, 55), gold), "cultist": ((190, 65, 50), (110, 35, 40), (255, 240, 120)),
                     "witch": ((100, 170, 220), (55, 95, 160), white)}[art]
        P(a, (11, 3), (18, 18), (4, 18)); P(b, (13, 7), (18, 18), (13, 18))
        E(a, 6, 2, 11, 10); E(black, 7, 5, 8, 6); eyes(eye, 8, 7, 4, 1); R(gold, 8, 14, 7, 1)
        L((130, 90, 55), (3, 4), (3, 19), 1)
        if art == "shaman":
            E((230, 225, 200), 1, 1, 5, 5); R(black, 2, 3); R(black, 4, 3); P((80, 190, 90), (14, 3), (19, 0), (17, 6))
        elif art == "cultist":
            P(a, (8, 4), (12, 0), (15, 4)); P((255, 150, 40), (1, 5), (3, 0), (5, 5)); R((255, 230, 90), 3, 3, 1, 2)
        else:
            P(b, (4, 5), (19, 5), (19, 6), (4, 6)); P(b, (8, 5), (14, 0), (15, 5)); P((190, 240, 255), (3, 0), (5, 3), (3, 6), (1, 3))
    elif art in ("ogre", "yeti"):
        a, b = ((170, 140, 90), (120, 95, 65)) if art == "ogre" else ((232, 240, 248), (155, 180, 210))
        E(a, 5, 6, 15, 12); E(a, 6, 0, 11, 9); E(a, 1, 7, 7, 10); E(b, 17, 7, 6, 10)
        R(b, 7, 17, 4, 3); R(b, 14, 17, 4, 3); eyes((220, 50, 40), 8, 3, 4); R(black, 8, 6, 7, 2); R(white, 9, 6); R(white, 13, 7)
        if art == "ogre":
            R((100, 65, 45), 7, 13, 11, 4); L((120, 80, 50), (21, 14), (21, 3), 2); E((100, 65, 45), 18, 0, 6, 7)
            R(gold, 11, 13, 3, 2)
        else:
            P((120, 200, 255), (6, 2), (3, 0), (8, 1)); P((120, 200, 255), (16, 2), (20, 0), (14, 1))
            E((120, 150, 195), 7, 2, 9, 6); eyes((255, 80, 60), 8, 3, 4); R(white, 9, 6, 1, 2); R(white, 13, 6, 1, 2)
            for x in (6, 9, 13, 16): R(b, x, 14, 1, 3)
    elif art == "treant":
        R((110, 78, 50), 7, 7, 10, 11); R((85, 60, 40), 13, 7, 4, 11)
        for a, b in (((7, 11), (1, 7)), ((17, 10), (22, 5)), ((8, 17), (3, 19)), ((15, 17), (21, 19))): L((110, 78, 50), a, b, 3)
        for x, y in ((3, 0), (9, 0), (14, 2), (0, 3), (19, 1)): E((60, 140, 65), x, y, 7, 6); R((120, 200, 90), x + 2, y + 1, 2, 1)
        eyes((255, 200, 50), 8, 10); R(black, 9, 14, 5, 2)
    elif art == "imp":
        P((120, 40, 50), (13, 9), (23, 2), (21, 9), (23, 13), (16, 12)); E((215, 75, 55), 6, 8, 10, 9); E((215, 75, 55), 4, 2, 11, 9)
        P(gold, (5, 4), (3, 0), (8, 3)); P(gold, (12, 3), (16, 0), (14, 5)); eyes(gold, 6, 5, 4); R(white, 7, 8, 4, 1)
        for x in (7, 13): R((150, 45, 45), x, 15, 2, 5)
        L((150, 45, 45), (15, 14), (21, 17)); P((150, 45, 45), (21, 15), (23, 18), (20, 19))
    elif art == "scorpion":
        a, b = (205, 110, 45), (135, 60, 35)
        E(a, 6, 11, 13, 7)
        for x in (8, 11, 14, 17): L(b, (x, 15), (x - 2, 19), 1); L(b, (x, 15), (x + 2, 19), 1)
        for x, y in ((17, 10), (19, 7), (18, 4), (15, 2)): E(a, x, y, 5, 5)
        P((255, 230, 90), (15, 3), (11, 6), (16, 6))
        E(a, 0, 6, 7, 6); R(black, 0, 8, 3, 1); L(b, (4, 11), (8, 14), 2); eyes((20, 10, 10), 8, 12, 3, 1)
    elif art == "golem":
        a, b, glow = (105, 95, 108), (70, 62, 78), (255, 130, 40)
        P(a, (5, 7), (11, 5), (19, 7), (18, 16), (7, 16)); R(a, 8, 1, 8, 6); R(a, 1, 7, 5, 11); R(b, 19, 7, 4, 11)
        R(b, 7, 16, 4, 4); R(b, 14, 16, 4, 4); eyes(glow, 9, 3, 4); L(glow, (9, 8), (13, 12)); L(glow, (13, 12), (11, 15)); L(glow, (13, 12), (17, 10)); L(glow, (2, 10), (4, 15))
    elif art == "crystal":
        a, b, hi = (120, 200, 245), (70, 125, 195), (225, 250, 255)
        P(a, (12, 0), (18, 9), (12, 19), (6, 9)); P(b, (12, 0), (18, 9), (12, 19)); P(a, (4, 8), (7, 14), (3, 19), (0, 13)); P(b, (20, 7), (23, 14), (19, 19), (17, 12))
        L(hi, (11, 2), (8, 8)); eyes(black, 9, 8, 4); R(hi, 10, 13, 4, 1)
    elif art == "wisp":
        a = (150, 225, 255)
        P(a, (7, 9), (12, 0), (14, 5), (18, 2), (18, 11)); E(a, 5, 5, 14, 11)
        P((90, 170, 230), (8, 14), (17, 13), (23, 19), (13, 17)); E((230, 250, 255), 7, 8, 9, 7); eyes((30, 60, 120), 8, 10, 4)
        for x, y in ((2, 4), (21, 7), (3, 16)): R((230, 250, 255), x, y, 2, 2)
    elif art == "beetle":
        a, b = (70, 135, 185), (40, 80, 125)
        E(a, 5, 4, 18, 13); L(b, (14, 4), (14, 16)); R((190, 235, 255), 8, 6, 4, 2); R((190, 235, 255), 17, 7, 3, 1)
        E(b, 1, 9, 9, 8); P((200, 240, 255), (3, 10), (0, 2), (6, 8)); R((255, 220, 80), 3, 12, 2, 2)
        for x in (6, 11, 16, 20): L(b, (x, 15), (x - 1, 19), 2)
    elif art.startswith("squire_"):      # a pocket-sized guard: plain helm, one trim colour
        theme = art[7:]
        dark, light, glow = GUARD_COLORS[theme]
        for x in (8, 13):
            R(dark, x, 15, 3, 4)
        P(dark, (7, 10), (17, 10), (16, 16), (8, 16))
        R(glow, 11, 12, 2, 2)
        pygame.draw.rect(s, light, (7, 3, 10, 8), border_radius=2)
        R(black, 8, 6, 8, 2)
        for x in (9, 13):
            R(glow, x, 6)
        L(dark, (6, 12), (3, 14), 2)
        L(light, (3, 17), (3, 8))
        if theme == "thorn":
            P(light, (7, 4), (3, 1), (9, 3))
            P(light, (17, 4), (21, 1), (15, 3))
        elif theme == "ember":
            P((255, 140, 40), (9, 3), (12, 0), (15, 3))
        else:
            for x in (9, 12, 15):
                P(glow, (x - 1, 3), (x, 0), (x + 1, 3))
    elif art == "knight":
        a, b = (120, 110, 150), (75, 65, 105)
        R(a, 7, 7, 10, 9); R(b, 13, 7, 4, 9); R(a, 8, 1, 8, 7); R(black, 8, 4, 7, 2); eyes((200, 120, 255), 9, 4, 3, 1)
        P((180, 60, 90), (12, 1), (18, 0), (15, 4)); R(b, 8, 16, 3, 4); R(b, 13, 16, 3, 4)
        P((160, 150, 190), (1, 7), (7, 7), (7, 14), (4, 17), (1, 14)); R(gold, 3, 9, 2, 5); L(white, (20, 15), (20, 1), 2); R(gold, 18, 13, 5, 1)
    elif art == "seraph":
        for sx in (1, -1):
            for k in range(3):
                x = 12 + sx * (3 + k * 3)
                P((225, 215, 245) if k % 2 else (180, 160, 215), (12, 8), (x, 1 + k * 3), (x + sx * 2, 12 + k * 2))
        P((245, 240, 225), (12, 6), (16, 18), (8, 18)); E((245, 215, 190), 9, 2, 7, 7); eyes((120, 60, 200), 10, 5, 3, 1); E(gold, 8, 0, 9, 2)
    elif art == "thornlord":
        a, b, leaf = (105, 75, 48), (70, 48, 35), (70, 140, 60)
        for x, y in ((3, 8), (31, 8), (0, 15), (34, 15)): E(leaf, x, y, 9, 8)
        P(a, (12, 12), (30, 12), (33, 31), (9, 31)); P(b, (23, 12), (30, 12), (33, 31), (24, 31))
        for q, r in (((13, 16), (3, 23)), ((29, 16), (38, 23)), ((13, 30), (5, 37)), ((29, 30), (36, 37)), ((21, 30), (21, 37))): L(a, q, r, 4)
        for q, r in (((4, 22), (1, 28)), ((4, 22), (6, 28)), ((37, 22), (40, 28)), ((37, 22), (35, 28))): L(b, q, r, 2)
        E(a, 13, 5, 16, 13); P(gold, (14, 8), (13, 0), (18, 4), (21, 0), (24, 4), (29, 0), (28, 8)); R((220, 60, 80), 20, 5, 3, 2)
        eyes((255, 215, 40), 16, 10, 7, 3); L(black, (15, 8), (20, 10)); L(black, (27, 8), (22, 10)); P(black, (17, 15), (19, 17), (21, 15), (23, 17), (25, 15), (23, 19), (19, 19))
        P(leaf, (15, 17), (21, 28), (27, 17), (21, 21))
        for x, y in ((10, 20), (31, 21), (14, 27), (27, 26)): P((210, 200, 150), (x, y), (x + 2, y - 3), (x + 3, y + 1))
    elif art == "tyrant":
        a, b, glow = (195, 62, 45), (115, 32, 36), (255, 170, 40)
        P(b, (14, 14), (0, 3), (3, 15), (0, 24), (13, 22)); P(b, (28, 14), (41, 3), (38, 15), (41, 24), (29, 22))
        P(a, (10, 14), (32, 14), (28, 28), (14, 28)); E(a, 4, 13, 11, 11); E(a, 27, 13, 11, 11); R(a, 4, 20, 6, 11); R(a, 32, 20, 6, 11)
        for x in (4, 32): R(black, x, 31, 6, 2); R(gold, x, 25, 6, 2)
        R((60, 40, 50), 13, 26, 16, 6); R(gold, 19, 26, 4, 4); R(b, 14, 31, 5, 7); R(b, 23, 31, 5, 7)
        E(a, 13, 3, 16, 14); P((235, 225, 190), (14, 7), (7, 0), (12, 11)); P((235, 225, 190), (28, 7), (35, 0), (30, 11))
        eyes(glow, 16, 8, 7, 3); L(black, (15, 6), (20, 8)); L(black, (27, 6), (22, 8)); R(black, 17, 13, 9, 3)
        for x in (17, 20, 24): R(white, x, 13, 1, 2)
        L(glow, (17, 18), (21, 23)); L(glow, (21, 23), (26, 18)); R((255, 235, 120), 20, 20, 3, 3)
    elif art == "queen":
        a, b, ice = (180, 220, 255), (85, 115, 190), (225, 248, 255)
        P(b, (21, 10), (39, 36), (3, 36)); P(a, (21, 12), (31, 36), (11, 36))
        for x in (13, 21, 29): P(ice, (x, 24), (x + 2, 30), (x, 35), (x - 2, 30))
        R(ice, 14, 20, 14, 2); L(a, (16, 17), (7, 24), 3); L(a, (26, 17), (35, 22), 3)
        E((205, 225, 250), 13, 5, 16, 15); E((240, 225, 235), 15, 8, 12, 11); eyes((40, 110, 255), 17, 12, 6, 2); R((90, 90, 180), 19, 16, 5, 1)
        for x, h in ((13, 5), (17, 2), (21, 0), (25, 2), (29, 5)): P(ice, (x - 2, 8), (x, h), (x + 2, 8))
        R(gold, 15, 7, 13, 2); R((80, 160, 255), 20, 6, 3, 3)
        L((150, 160, 210), (5, 6), (5, 36), 2); P(ice, (5, 0), (9, 5), (5, 11), (1, 5)); R((80, 160, 255), 4, 4, 3, 3)
    elif art == "monarch":
        a, b, glow = (88, 60, 130), (38, 22, 62), (225, 160, 255)
        P(b, (21, 8), (41, 37), (32, 32), (26, 37), (21, 31), (15, 37), (9, 32), (1, 37))
        P(a, (13, 14), (29, 14), (27, 29), (15, 29)); E(gold, 8, 12, 9, 7); E(gold, 25, 12, 9, 7)
        R(black, 20, 18, 3, 8); R(glow, 20, 20, 3, 3); R(gold, 15, 27, 12, 2)
        E(a, 13, 3, 16, 14); E(black, 15, 6, 12, 10); eyes(glow, 17, 9, 6, 2); R(white, 19, 13, 5, 1)
        P(gold, (13, 7), (11, 0), (17, 4), (21, 0), (25, 4), (31, 0), (29, 7))
        for x, c in ((16, SHARD_COLORS[0]), (20, SHARD_COLORS[1]), (24, SHARD_COLORS[2])): R(c, x, 4, 2, 2)
        L(a, (13, 18), (5, 24), 3); L(a, (29, 18), (36, 23), 3); L(white, (37, 34), (37, 5), 2); R(gold, 34, 27, 7, 2)
        for x, y in ((3, 8), (38, 2), (6, 17)): R(glow, x, y, 2, 2)
    if atk and not boss and art not in ("wolf", "hound", "fox"):
        if art in ("slime", "magma", "shroom"):                                                 # squash before the hit
            w, h = s.get_size()
            q = pygame.transform.scale(s, (w, int(h * .76)))
            s = pygame.Surface((w, h), pygame.SRCALPHA)
            s.blit(q, (0, h - q.get_height()))
        else:                                                                                   # lean into the strike
            w, h = s.get_size()
            q = pygame.transform.rotate(s, 9)
            s = pygame.Surface((w, h), pygame.SRCALPHA)                 # keep the canvas size so nothing shifts or breaks
            s.blit(q, q.get_rect(midbottom=(w // 2, h + 1)))
    return s


def enemy_sprite(kind, scale, flash=False, atk=False):
    key = ("enemy", kind, round(scale, 2), flash, atk)
    if key not in _cache:
        s = outline(draw_model(ENEMIES[kind]["art"], atk), flash)
        _cache[key] = pygame.transform.scale(s, (int(s.get_width() * scale), int(s.get_height() * scale)))
    return _cache[key]


LORE_KILLS, BOSS_LORE_KILLS = 100, 5          # kills before a creature's hidden lore opens (bosses need far fewer)


def lore_goal(kind):
    return BOSS_LORE_KILLS if ("boss" in ENEMIES[kind] or kind in BOSSES) else LORE_KILLS


def bestiary_image(kind, size, t=0.0):
    """A creature's sprite fitted into size x size (bosses use their layered models, drawn once and cached)."""
    key = ("best", kind, size)
    if key not in _cache:
        art = ENEMIES[kind]["art"]
        if art in BOSS_ART:
            img = BOSS_ART[art][0](0.0, 0, 0, 1, 0, False)
        else:
            img = enemy_sprite(kind, 2)
        box_ = img.get_bounding_rect()
        img = img.subsurface(box_)
        k = min(size / img.get_width(), size / img.get_height(), 4)
        _cache[key] = pygame.transform.scale(img, (max(1, int(img.get_width() * k)), max(1, int(img.get_height() * k))))
    return _cache[key]


def silhouette(img):
    """The creature's outline as a flat dark shape, for anything not yet defeated."""
    out = img.copy()
    out.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
    out.fill((74, 64, 104, 0), special_flags=pygame.BLEND_RGB_ADD)
    return out


def scrollbar(s, x, y, h, first, shown, total):
    """A skinny scroll bar: track plus a thumb sized to what is visible."""
    if total <= shown:
        return
    pygame.draw.rect(s, (46, 38, 68), (x, y, 3, h))
    th = max(10, int(h * shown / total))
    ty = y + int((h - th) * first / max(1, total - shown))
    pygame.draw.rect(s, (200, 180, 120), (x, ty, 3, th))


COLLECTION = [  # (name, how to find it, earned?)  Add new secrets and unlockables here.
    ("The Triune Crown", "Defeat the Hollow Monarch.", lambda h: "ending" in h.seen),
    ("Rainbow colour", "Finish the game.", lambda h: "ending" in h.seen),
    ("The Black Hole", "Defeat the Hollow Monarch.", lambda h: FINAL_NODE in h.cleared),
    ("Prismatic gear", "Earn a very rare achievement.", lambda h: "swift" in h.achv),
    ("Palace floor 10", "Climb to floor 10 of the Hollow Palace.", lambda h: h.counts.get("palace", 0) >= 10),
    ("Palace floor 25", "Climb to floor 25 of the Hollow Palace.", lambda h: h.counts.get("palace", 0) >= 25),
    ("Boss Rush clear", "Beat all seven bosses in a row.", lambda h: h.counts.get("rush_clears", 0) >= 1),
    ("Timed Trial clear", "Defeat three wardens and the Monarch at once.", lambda h: h.counts.get("trial_clears", 0) >= 1),
    ("Leafy Afro", "Defeat the Thorn Lord.", lambda h: 5 in h.cleared),
    ("Volcano Pack", "Defeat the Ember Tyrant.", lambda h: 12 in h.cleared),
    ("Ice Scarf", "Defeat the Frost Queen.", lambda h: 18 in h.cleared),
    ("Cosmic Cape and Hood", "Defeat the Hollow Monarch.", lambda h: FINAL_NODE in h.cleared),
    ("Feather Hat", "Something flies over the Verdant March.", lambda h: "feather" in h.seen),
    ("Rabbit's Foot", "Something fast, with long ears.", lambda h: "rabbitfoot" in h.seen),
    ("White Mink Coat", "Frostveil's wolves are lonely.", lambda h: "furcoat" in h.seen),
    ("NES Controller Ring", "An old code, entered on the title screen.", lambda h: "nes" in h.seen),
    ("Sparring Partner", "The Training Yard dummies have had enough.", lambda h: "dummy" in h.achv),
    ("Ringing Faith", "The Ash Chapel has a bell.", lambda h: "bell" in h.achv),
]


def mod_icon(s, x, y, mod):
    """11x11 status badge centred on x, y."""
    c = MODS[mod][1]
    pygame.draw.circle(s, (20, 16, 28), (x, y), 7)
    pygame.draw.circle(s, c, (x, y), 7, 1)
    if mod == "poison":        # venom droplet
        pygame.draw.polygon(s, c, [(x, y - 5), (x + 3, y + 1), (x - 3, y + 1)])
        pygame.draw.circle(s, c, (x, y + 2), 3)
        s.fill((240, 255, 220), (x - 2, y + 1, 1, 2))
    elif mod == "burn":        # flame
        pygame.draw.polygon(s, c, [(x - 1, y - 6), (x + 2, y - 2), (x + 3, y - 4), (x + 4, y + 1),
                                   (x + 2, y + 5), (x - 2, y + 5), (x - 4, y + 1), (x - 2, y - 1)])
        pygame.draw.polygon(s, (255, 235, 120), [(x, y - 1), (x + 2, y + 3), (x, y + 4), (x - 2, y + 3)])
    elif mod == "armored":     # riveted shield
        pygame.draw.polygon(s, c, [(x - 4, y - 5), (x + 4, y - 5), (x + 4, y), (x, y + 5), (x - 4, y)])
        pygame.draw.line(s, (90, 82, 112), (x, y - 4), (x, y + 3))
        s.fill((250, 248, 255), (x - 3, y - 4, 2, 2))
    else:                      # rimed: ice crystal
        pygame.draw.polygon(s, c, [(x, y - 6), (x + 3, y - 2), (x + 3, y + 2), (x, y + 6), (x - 3, y + 2), (x - 3, y - 2)])
        pygame.draw.line(s, (245, 252, 255), (x, y - 4), (x, y + 3))
        pygame.draw.line(s, (245, 252, 255), (x - 2, y - 1), (x, y + 1))


def material(level):
    return [m for m in MATERIALS if level >= m[0]][-1]


def hero_sprite(look, gear, scale, flash=False, shock=False):
    """Layered back / three-quarter view; equipped gear is visible."""
    col = {k: v[look[k]][1] for k, v in LOOK_OPTIONS.items()}
    prism = any(i and i.get("admin") for i in gear.values())
    shift = int(pygame.time.get_ticks() / 150) % 24 if prism or RAINBOW in col.values() else 0     # rainbow hues cycle
    col = {k: rainbow_color() if v == RAINBOW else v for k, v in col.items()}
    gkey = tuple((s, i["kind"], i["ilvl"], i["rarity"], bool(i.get("admin")), bool(i.get("crown"))) if i else None for s, i in gear.items())
    key = ("hero", tuple(look.values()), gkey, scale, flash, shift, shock)
    if key in _sprites:
        return _sprites[key]
    s = pygame.Surface((26, 28), pygame.SRCALPHA)
    fav, skin, boot = col["Favorite"], col["Skin"] or PAL["f"], col["Boots"]
    style, extra = (LOOK_OPTIONS[k][look[k]][0] for k in ("Hair Style", "Accessory"))
    shirt_name = LOOK_OPTIONS["Shirt"][look["Shirt"]][0]
    cloth, tress = col["Accessory Color"], col["Hair"]

    def r(c, x, y, w=1, h=1):
        pygame.draw.rect(s, c, (x, y, w, h))

    def mat(slot):
        if gear[slot].get("admin"):                   # prismatic admin gear cycles through the rainbow
            return rainbow_color(SLOTS.index(slot) * 3)
        return material(gear[slot]["ilvl"])[2]
    if extra == "Cape":                    # behind everything else
        pygame.draw.polygon(s, cloth, [(8, 11), (17, 11), (15, 21), (9, 25), (1, 25), (3, 18), (6, 12)])
        pygame.draw.line(s, shade(cloth, 35), (6, 14), (3, 23))
        pygame.draw.line(s, shade(cloth, -40), (8, 20), (6, 24))
    elif extra == "Cosmic Cape":           # his own cape: a night sky with stars and a little galaxy
        pts = [(8, 11), (17, 11), (15, 21), (9, 25), (1, 25), (3, 18), (6, 12)]
        pygame.draw.polygon(s, (22, 12, 40), pts)
        pygame.draw.polygon(s, (96, 58, 140), pts, 1)
        for i, (x, y) in enumerate(((6, 14), (5, 19), (3, 22), (7, 22), (4, 20), (2, 24), (9, 24), (6, 17))):
            s.set_at((x, y), (255, 255, 255) if i % 2 else (200, 180, 255))
        for x, y in ((4, 17), (5, 16), (3, 18)):
            s.set_at((x, y), (150, 110, 220))
    for x in (9, 14):
        r(col["Pants"], x, 20, 3, 5)
        r(shade(col["Pants"], 22), x, 20, 1, 5)
        r(boot, x, 25, 4, 2)
        r(shade(boot, 30), x, 25, 4, 1)
    r(shade(col["Pants"], -25), 9, 19, 8, 2)
    r(col["Shirt"], 8, 12, 10, 8)
    r(shade(col["Shirt"], 25), 9, 12, 2, 7)
    r(shade(col["Shirt"], -30), 8, 18, 10, 1)
    for x in (6, 18):
        r(col["Shirt"], x, 13, 2, 4)
        r(skin, x, 17, 2, 3)
    if gear.get("chest"):
        m = mat("chest")
        r(m, 8, 12, 10, 7)
        r(shade(m, 35), 9, 13, 2, 5)
        r(shade(m, -35), 16, 13, 2, 5)
        r(fav, 8, 18, 10, 1)
        r(fav, 12, 13, 2, 4)
        if gear["chest"]["kind"] != "Jerkin":
            r(m, 6, 12, 3, 3)
            r(m, 17, 12, 3, 3)
        for x in (6, 8, 17, 19):          # bristles in favourite colour
            r(fav, x, 10 + (x in (8, 17)), 1, 2)
    else:                                  # collar, seam, belt and satchel
        r(shade(col["Shirt"], 45), 10, 12, 6, 1)
        r(shade(col["Shirt"], -45), 13, 13, 1, 5)
        r(shade(col["Shirt"], -45), 16, 14, 1, 3)
        for i in range(7):
            r((110, 75, 45), 9 + i, 12 + i, 2, 1)
        r((135, 95, 58), 15, 17, 3, 4)
        r((235, 200, 100), 16, 18)
    r((70, 45, 32), 8, 19, 10, 1)
    r((235, 200, 100), 12, 19, 2, 1)
    for x in (6, 18):
        r(shade(col["Shirt"], -40), x, 16, 2, 1)
        r(shade(skin, -35), x + 1, 18, 1, 2)
    for x in (9, 14):
        r(shade(col["Pants"], -35), x + 1, 22, 2, 1)
        r((45, 30, 25), x, 26, 4, 1)
        r((200, 170, 110), x + 2, 25, 1, 1)
    if shirt_name == "Fur Coat" and not gear.get("chest"):      # a white mink coat
        white, grey = (246, 246, 248), (200, 200, 210)
        r(white, 8, 12, 10, 8)
        r(white, 7, 11, 12, 2)
        r(white, 7, 19, 12, 2)
        r(white, 6, 13, 2, 4)
        r(white, 18, 13, 2, 4)
        r(white, 6, 16, 2, 2)
        r(white, 18, 16, 2, 2)
        r(shade(grey, -30), 12, 13, 1, 6)
        for x, y in ((9, 13), (15, 14), (10, 16), (14, 17), (16, 15), (9, 19), (13, 19), (17, 20)):
            r(grey, x, y)
    if gear.get("amulet"):
        r((240, 205, 90), 10, 11, 6, 1)
        r(fav, 12, 12, 2, 1)
    if extra == "Volcano Pack":
        rock, rock3 = (74, 52, 56), (48, 32, 40)
        r(rock, 5, 13, 5, 7)
        pygame.draw.polygon(s, rock3, [(5, 13), (6, 9), (9, 9), (10, 13)])
        r((255, 150, 50), 6, 9, 3, 1)
        r((255, 110, 40), 7, 10, 1, 3)
        r((255, 110, 40), 9, 14, 1, 3)
        r(shade(rock, 35), 5, 14, 1, 5)
        s.set_at((7, 7), (255, 190, 70))
        s.set_at((6, 6), (255, 120, 40))
        s.set_at((8, 5), (150, 140, 150))
    if extra == "Backpack":
        r(cloth, 5, 12, 5, 8)
        r(shade(cloth, 35), 6, 13, 3, 1)
        r(shade(cloth, -40), 5, 16, 5, 1)
        r((235, 200, 100), 7, 16)
    r(skin, 9, 5, 8, 7)
    if style not in ("Bald", "Mohawk"):
        r(tress, 9, 4, 7, 6)
        r(shade(tress, 30), 10, 5, 3, 1)
        r(tress, 8, 6, 1, 5)
        r(tress, 10, 10, 3, 1)
        for hx, hy in ((9, 7), (12, 8), (14, 5), (11, 6), (13, 4)):
            r(shade(tress, -28), hx, hy, 1, 2)
        r(shade(tress, 55), 11, 4, 2, 1)
    if style == "Long":
        r(tress, 7, 6, 4, 10)
        r(tress, 8, 16, 2, 2)
        r(shade(tress, 30), 8, 8, 1, 7)
        r(shade(tress, -30), 10, 11, 1, 5)
    elif style == "Ponytail":
        r(tress, 6, 6, 3, 3)
        r(tress, 5, 8, 3, 6)
        r(tress, 5, 14, 2, 2)
        r(fav, 7, 8, 2, 1)
    elif style == "Spiky":
        for x, tall in ((7, 2), (10, 3), (13, 3)):
            pygame.draw.polygon(s, tress, [(x, 5), (x + 1, 4 - tall), (x + 3, 5)])
        r(tress, 6, 7, 3, 1)
        r(tress, 7, 10, 2, 1)
    elif style == "Mohawk":
        r(tress, 9, 4, 7, 2)
        r(tress, 10, 2, 5, 2)
        r(shade(tress, 40), 11, 1, 3, 1)
        r(tress, 8, 5, 2, 4)
    elif style == "Bun":
        pygame.draw.circle(s, tress, (8, 4), 3)
        r(shade(tress, 45), 7, 3, 2, 1)
    elif style == "Bald":
        r(shade(skin, 30), 11, 5, 3, 1)
    r(skin, 13, 8, 2, 2)                   # ear
    r(shade(skin, -45), 14, 9)
    r((255, 255, 255), 15, 6 if shock else 7, 1, 3 if shock else 2)
    r(col["Eyes"] or PAL["k"], 16, 7, 1, 2)
    r(shade(tress, -20), 15, 5 if shock else 6, 2, 1)
    r((205, 130, 110), 16, 9)
    r(shade(skin, -30), 11, 11, 5, 1)
    hat, hc = LOOK_OPTIONS["Hat"][look["Hat"]][0], col["Hat Color"]
    if hat == "Cap":
        r(hc, 9, 3, 8, 3)
        r(shade(hc, -35), 15, 5, 5, 1)
    elif hat == "Hood":
        r(hc, 8, 3, 8, 3)
        r(hc, 7, 5, 4, 7)
    elif hat == "Wizard":
        r(hc, 7, 5, 12, 1)
        for i in range(5):
            r(hc, 9 + i // 2, 4 - i, 8 - i * 3 // 2, 1)
        r(fav, 10, 4, 6, 1)
    elif hat == "Straw":
        r(hc, 6, 5, 14, 1)
        r(hc, 9, 2, 8, 3)
        r(shade(hc, -45), 9, 4, 8, 1)
    elif hat == "Bandana":
        r(hc, 8, 4, 9, 2)
        r(hc, 6, 5, 2, 2)
        r(shade(hc, -35), 5, 7, 2, 3)
    elif hat == "Horned Helm":
        steel = (150, 150, 168)
        r(steel, 8, 3, 9, 3)
        r(shade(steel, 40), 10, 3, 4, 1)
        r(hc, 8, 5, 9, 1)
        for x, d in ((7, -1), (17, 1)):
            r((235, 225, 195), x, 3, 1, 2)
            r((235, 225, 195), x + d, 1, 1, 3)
    elif hat == "Circlet":
        r((240, 200, 70), 9, 5, 8, 1)
        r(hc, 14, 4, 2, 2)
    elif hat == "Top Hat":
        r(shade(hc, -15), 7, 4, 12, 1)
        r(hc, 9, 0, 8, 4)
        r(fav, 9, 3, 8, 1)
    elif hat == "Flower":
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            r(hc, 10 + dx, 5 + dy)
        r((255, 230, 90), 10, 5)
    elif hat == "Leafy Afro":              # a puff of leaves in the Thorn Lord's greens
        for (cx, cy, rad), col in (((11, 4, 5), (38, 78, 40)), ((7, 6, 3), (38, 78, 40)), ((15, 3, 3), (38, 78, 40)),
                                   ((11, 3, 4), (52, 112, 54)), ((7, 5, 2), (52, 112, 54)), ((15, 2, 2), (52, 112, 54))):
            pygame.draw.circle(s, col, (cx, cy), rad)
        for x, y in ((9, 1), (12, 0), (14, 2), (7, 4), (11, 3)):
            r((92, 160, 66), x, y)
        s.set_at((13, 2), (255, 230, 90))
        s.set_at((8, 3), (235, 140, 165))
    elif hat == "Feather":                 # tucked behind the ear
        pygame.draw.polygon(s, (190, 225, 245), [(12, 9), (7, 5), (8, 2), (11, 6)])
        pygame.draw.line(s, (120, 190, 230), (12, 9), (8, 3))
        s.set_at((8, 2), (80, 150, 210))
    elif hat == "Cosmic Hood":             # the Monarch's purple hood with stars in it
        hood = (62, 36, 98)
        r(hood, 8, 3, 8, 3)
        r(hood, 7, 5, 4, 7)
        r((150, 110, 220), 8, 3, 8, 1)
        r((40, 22, 66), 9, 6, 2, 5)
        for x, y, c in ((10, 4, (255, 255, 255)), (8, 7, (200, 180, 255)), (9, 10, (255, 255, 255)), (7, 9, (200, 180, 255)), (14, 3, (255, 240, 190))):
            s.set_at((x, y), c)
    if extra == "Ice Scarf":
        ice, white = (150, 210, 250), (225, 245, 255)
        r(ice, 8, 11, 10, 2)
        r(white, 10, 11, 5, 1)
        r(ice, 6, 12, 3, 2)
        r(ice, 4, 13, 3, 5)
        r(white, 5, 13, 1, 4)
        r((96, 150, 214), 4, 17, 3, 1)
        s.set_at((4, 18), white)
        s.set_at((6, 18), ice)
        s.set_at((13, 10), white)
    if extra == "Scarf":
        r(cloth, 8, 11, 10, 2)
        r(shade(cloth, 35), 10, 11, 5, 1)
        r(cloth, 6, 12, 3, 2)
        r(cloth, 4, 13, 3, 5)
        r(shade(cloth, -40), 4, 17, 3, 1)
    if gear.get("gloves"):
        for x in (6, 18):
            r(mat("gloves"), x, 17, 2, 3)
            r(fav, x, 16, 2, 1)
    w = gear.get("weapon")
    if w:
        m = mat("weapon")
        edge = RARITIES[w["rarity"]][1] if w["rarity"] >= 3 else shade(m, 50)
        if w["kind"] == "Sword":
            r(m, 20, 6, 2, 11)
            r(edge, 21, 6, 1, 11)
            r(fav, 18, 17, 6, 1)
        elif w["kind"] == "Axe":
            r((120, 80, 50), 20, 7, 1, 14)
            r(m, 21, 7, 4, 6)
            r(edge, 24, 7, 1, 6)
            r(fav, 20, 14, 1, 2)
        else:
            r((120, 80, 50), 20, 4, 1, 20)
            r(m, 19, 1, 3, 4)
            r(edge, 20, 0, 1, 4)
            r(fav, 19, 5, 3, 1)
        r(mat("gloves") if gear.get("gloves") else skin, 19, 17, 3, 2)
    o = gear.get("shield")
    if o:
        m = mat("shield")
        if o["kind"] == "Buckler":
            pygame.draw.circle(s, m, (5, 17), 4)
        elif o["kind"] == "Ward":
            pygame.draw.polygon(s, m, [(5, 11), (9, 17), (5, 23), (1, 17)])
        else:
            pygame.draw.polygon(s, m, [(1, 12), (8, 12), (8, 18), (4, 23), (1, 18)])
        r(fav, 4, 15, 2, 5)
        r(fav, 3, 16, 4, 2)
    if gear.get("ring"):
        r(fav, 19, 19)
    if gear.get("relic"):
        r((230, 195, 100), 14, 19, 3, 3)
        r(fav, 15, 20)
    if gear.get("orb"):
        pygame.draw.circle(s, fav, (3, 5), 3)
        r((255, 255, 255), 2, 3, 2, 1)
    if gear.get("relic") and gear["relic"].get("crown"):          # the Triune Crown sits on his head
        gold, lit, shd = (232, 176, 52), (255, 238, 160), (168, 112, 34)
        r(gold, 8, 3, 10, 2)
        for x, h in ((8, 3), (12, 4), (16, 3)):
            r(gold, x, 3 - h + 2, 2, h)
            r(lit, x, 3 - h + 2)
        r(shd, 8, 4, 10, 1)
        for i, x in enumerate((9, 12, 15)):
            r(SHARD_COLORS[i], x, 3)
    mask = pygame.mask.from_surface(s)
    out = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        out.blit(mask.to_surface(setcolor=PAL["k"], unsetcolor=(0, 0, 0, 0)), (dx, dy))
    out.blit(s, (0, 0))
    if flash:
        out = pygame.mask.from_surface(out).to_surface(setcolor=(255, 255, 255), unsetcolor=(0, 0, 0, 0))
    if len(_sprites) > 900:
        _sprites.clear()
    _sprites[key] = pygame.transform.scale(out, (26 * scale, 28 * scale))
    return _sprites[key]


def item_icon(item, fav):
    prism = item.get("admin")
    key = ("icon", item["slot"], item["kind"], item["ilvl"], item["rarity"], fav, int(pygame.time.get_ticks() / 150) % 24 if prism else 0)
    if key not in _sprites:
        s = pygame.Surface((18, 18), pygame.SRCALPHA)
        d, m, wood, gold = pygame.draw, material(item["ilvl"])[2], (120, 80, 50), (235, 200, 90)
        if prism:
            m = rainbow_color(SLOTS.index(item["slot"]) * 3)
        hi, lo, kind, slot = shade(m, 50), shade(m, -45), item["kind"], item["slot"]
        if slot == "weapon":
            if kind == "Sword":
                d.line(s, m, (5, 12), (15, 2), 3)
                d.line(s, hi, (6, 11), (15, 2))
                d.line(s, fav, (3, 9), (8, 14), 2)
                d.line(s, wood, (2, 15), (5, 12), 2)
            elif kind == "Axe":
                d.line(s, wood, (3, 15), (13, 4), 2)
                d.polygon(s, m, [(8, 3), (13, 1), (17, 8), (13, 10)])
                d.line(s, hi, (13, 1), (17, 8))
                d.circle(s, fav, (7, 11), 2)
            else:
                d.line(s, wood, (2, 16), (12, 6), 2)
                d.polygon(s, m, [(10, 5), (16, 1), (13, 8)])
                d.line(s, fav, (8, 8), (11, 11), 2)
        elif slot == "shield":
            if kind == "Buckler":
                d.circle(s, m, (9, 9), 7)
                d.circle(s, hi, (9, 9), 7, 1)
            else:
                pts = ([(9, 1), (16, 9), (9, 17), (2, 9)] if kind == "Ward"
                       else [(3, 2), (15, 2), (14, 11), (9, 16), (4, 11)])
                d.polygon(s, m, pts)
                d.polygon(s, hi, pts, 1)
            d.rect(s, fav, (8, 5, 3, 9))
            d.rect(s, fav, (6, 7, 7, 3))
        elif slot == "chest":
            pts = [(2, 4), (6, 3), (9, 5), (12, 3), (16, 4), (15, 9), (13, 9), (13, 16), (5, 16), (5, 9), (3, 9)]
            d.polygon(s, m, pts)
            d.polygon(s, hi, pts, 1)
            d.line(s, fav, (6, 14), (12, 14), 2)
            d.line(s, fav, (9, 7), (9, 12), 2)
            if kind != "Jerkin":
                for x in (3, 5, 13, 15):
                    d.line(s, fav, (x, 0), (x, 3))
        elif slot == "gloves":
            d.rect(s, m, (5, 6, 8, 7))
            for x in (5, 8, 11):
                d.rect(s, m, (x, 2, 2, 5))
                d.line(s, hi, (x, 2), (x, 5))
            d.rect(s, m, (13, 8, 3, 3))
            d.rect(s, lo, (5, 13, 8, 3))
            d.line(s, fav, (5, 13), (12, 13), 2)
            if kind == "Gauntlets":
                d.line(s, fav, (6, 9), (11, 9), 2)
        elif slot == "ring" and kind == "Controller":       # the NES pad, worn as a ring
            d.circle(s, (150, 150, 160), (9, 11), 6, 2)
            d.rect(s, (200, 200, 206), (3, 1, 12, 7))
            d.rect(s, (60, 60, 70), (4, 4, 5, 1))
            d.rect(s, (60, 60, 70), (6, 2, 1, 5))
            d.rect(s, (210, 50, 50), (10, 4, 2, 2))
            d.rect(s, (210, 50, 50), (13, 4, 1, 2))
        elif slot == "ring":
            d.circle(s, m, (9, 11), 6, 2 if kind == "Band" else 3)
            if kind == "Loop":
                d.circle(s, hi, (9, 11), 4, 1)
            d.circle(s, fav, (9, 5), 3)
            s.set_at((8, 4), (255, 255, 255))
        elif slot == "amulet":
            d.lines(s, gold, False, [(3, 1), (6, 7), (9, 9), (12, 7), (15, 1)], 1)
            if kind == "Talisman":
                d.polygon(s, m, [(9, 7), (14, 12), (9, 17), (4, 12)])
            else:
                d.circle(s, m, (9, 12), 5 if kind == "Pendant" else 4)
            d.circle(s, fav, (9, 12), 2)
        elif slot == "relic":
            if kind == "Tome":
                d.rect(s, lo, (3, 2, 12, 14))
                d.rect(s, (230, 220, 190), (13, 3, 2, 12))
                d.rect(s, fav, (6, 6, 5, 5))
            elif kind == "Horn":
                d.polygon(s, m, [(2, 3), (8, 4), (13, 8), (16, 15), (12, 14), (8, 10), (3, 8)])
                d.line(s, fav, (6, 5), (5, 9), 2)
                d.line(s, fav, (12, 8), (9, 12), 2)
            elif kind == "Foot":
                d.ellipse(s, (235, 225, 210), (5, 7, 9, 10))
                for tx, ty in ((5, 6), (8, 4), (11, 4), (14, 6)):
                    d.circle(s, (235, 225, 210), (tx, ty + 1), 2)
                d.rect(s, gold, (7, 1, 5, 3))
                d.line(s, (255, 235, 150), (9, 0), (9, 1))
            elif kind == "Crown":
                d.polygon(s, gold, [(2, 14), (1, 4), (5, 8), (9, 2), (13, 8), (17, 4), (16, 14)])
                d.rect(s, (200, 150, 60), (2, 12, 15, 4))
                for i, x in enumerate((4, 9, 14)):
                    d.rect(s, SHARD_COLORS[i], (x, 12, 2, 2))
            else:
                d.rect(s, m, (6, 2, 7, 6))
                d.rect(s, m, (4, 8, 11, 6))
                d.rect(s, lo, (3, 14, 13, 3))
                d.rect(s, fav, (7, 4, 2, 2))
                d.rect(s, fav, (10, 4, 2, 2))
        else:                       # orb on a stand
            d.polygon(s, m, [(4, 17), (14, 17), (12, 13), (6, 13)])
            d.circle(s, shade(fav, -80), (9, 8), 7)
            d.circle(s, fav, (8, 7), 5)
            s.set_at((6, 5), (255, 255, 255))
            s.set_at((7, 4), (255, 255, 255))
            if kind == "Eye":
                d.rect(s, (20, 10, 30), (8, 5, 2, 6))
        _sprites[key] = s
    return _sprites[key]


def pine(s, x, y, h, c):
    pygame.draw.rect(s, (75, 52, 38), (x - 1, y - 2, 3, 5))
    for i in range(3):
        w, top = h * (3 + i) // 9, y - h + i * h // 4
        pygame.draw.polygon(s, c, [(x - w, top + h // 3), (x, top), (x + w, top + h // 3)])
        pygame.draw.line(s, shade(c, 35), (x - w + 1, top + h // 3 - 1), (x, top))


def lava_peak(o, ax, ay, h, layer):
    """An erupting cone: a spiky burst with a yellow heart at the crater, orange flows down the face, dark cracks."""
    k = 1.0 - .35 * layer
    for i, dx in enumerate((-17, -8, 6, 19)):                       # thin dark cracks fanning out below
        pygame.draw.line(o, (128, 36, 30), (ax + dx // 4, ay + 6), (ax + dx * (h + 8) // 50, ay + h * (.8 + .05 * (i % 2))), 1)
    for i, (dx, ln) in enumerate(((-27, .72), (2, .95), (28, .58))):       # tapering flows
        ex, ey = ax + dx * h // 45, ay + h * ln
        mx = ax + dx * h // 90
        pts = [(ax - 2, ay + 3), (mx - 2, ay + h * ln * .5), (ex, ey), (ex + 1, ey), (mx + 2, ay + h * ln * .5), (ax + 2, ay + 3)]
        pygame.draw.polygon(o, (255, 125, 35), pts)
        pygame.draw.line(o, (255, 205, 80), (ax, ay + 4), (mx, ay + h * ln * .5), 1)
    for i in range(9):                                              # the burst: spiky streaks fanning from the crater
        a = -math.pi / 2 + (i - 4) * .26
        ln = (16 + 7 * math.sin(i * 2.3)) * k
        tip = (ax + math.cos(a) * ln, ay - 2 + math.sin(a) * ln)
        pygame.draw.line(o, (255, 125, 35), (ax + (i - 4), ay + 1), tip, 2)
    pygame.draw.polygon(o, (255, 205, 60), [(ax - 4, ay + 2), (ax - 2, ay - 9 * k), (ax, ay - 4), (ax + 2, ay - 12 * k), (ax + 4, ay + 2)])
    pygame.draw.polygon(o, (255, 245, 170), [(ax - 1, ay + 1), (ax, ay - 6 * k), (ax + 2, ay + 1)])
    for sx, sy in ((-18, -20), (13, -24), (22, -10), (-9, -28)):    # flying sparks
        pygame.draw.line(o, (255, 205, 60), (ax + sx * k, ay + sy * k), (ax + sx * k + 3, ay + sy * k - 1), 1)


def backdrop(region):
    key = ("bg", region)
    if key not in _cache:
        _, top, low, ground, far = REGIONS[region][:5]
        s = pygame.Surface(VIEW.size)
        if region == 3:                           # Ascension: open galaxy and floating rock
            galaxy(s, s.get_rect(), 5, [(96, 62, 24, (150, 110, 200), True), (600, 40, 12, (210, 130, 110), False),
                                        (300, 22, 5, (120, 180, 210), False)])
            rg = random.Random(31)                    # big overlapping low-alpha circles, some with a faint rim
            tones = [(150, 70, 210), (70, 110, 220), (220, 90, 150), (60, 170, 190)]
            for n in range(18):
                r, tone = rg.randrange(18, 64), rg.choice(tones)
                x, y = rg.randrange(-10, W + 10), rg.randrange(0, 150)
                s.blit(soft_circle(r, tone, rg.randrange(14, 30)), (x - r, y - r))
                if n % 3 == 0:
                    ring = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
                    pygame.draw.circle(ring, (*tone, 52), (r, r), r, 1)
                    s.blit(ring, (x - r, y - r))
            for x, y, w in ((232, 120, 22), (40, 132, 15), (610, 130, 18), (330, 168, 12), (180, 74, 9)):
                platform(s, x, y, w)
            platform(s, 484, 130, 150)
            platform(s, 132, 184, 92)
            _cache[key] = s
            return s
        for y in range(84):                       # banded sky
            t = (y // 6) * 6 / 84
            pygame.draw.line(s, [int(top[i] + (low[i] - top[i]) * t) for i in range(3)], (0, y), (W, y))
        rng = random.Random(region + 3)
        sun = [(255, 240, 180), (255, 150, 90), (230, 240, 255), (235, 210, 255)][region]
        pygame.draw.circle(s, shade(low, 25), (330, 34), 21)
        pygame.draw.circle(s, sun, (330, 34), 14)
        for _ in range(7 if region < 3 else 60):
            x, y = rng.randrange(W), rng.randrange(8, 52)
            if region == 3:
                s.set_at((x, y), (255, 245, 255))
                continue
            c = shade(low, 35 if region != 1 else -45)
            for dx, dy, w in ((0, 0, 46), (10, -5, 24), (24, -2, 30)):
                pygame.draw.ellipse(s, c, (x + dx, y + dy, w, 10))
        front = pygame.Surface(VIEW.size, pygame.SRCALPHA) if region == 1 else None      # the near ridge, redrawn over geysers
        craters, erupts = [], []
        for layer, (base, tint) in enumerate(((74, 40), (86, 5))):
            for x in range(-70 + layer * 35, W, 88):
                h = rng.randrange(22, 55 - layer * 18)
                c = shade(far, tint)
                if region == 0:                   # far hills sit in a blue haze so the trees read as a separate colour
                    k = .42 - .14 * layer
                    c = tuple(int(c[i] + ((120, 150, 190)[i] - c[i]) * k) for i in range(3))
                erupt = region == 1 and ((x + 70) // 88 + layer) % 3 == 0
                if region == 1 and not erupt:             # ordinary light brown mountains between the volcanoes
                    c = ((172, 130, 102), (144, 106, 84))[layer]
                if erupt:
                    erupts.append((x + 62, base - h, h, layer))
                outs = [s] + ([front] if front is not None and layer == 1 else [])
                ax = x + 62
                for o in outs:
                    pygame.draw.polygon(o, c, [(x, base + 8), (ax, base - h), (x + 138, base + 8)])
                    pygame.draw.polygon(o, shade(c, 16), [(ax, base - h), (x + 40, base - h // 3), (x + 58, base - h // 2)])
                    if region == 2:               # rock face, ridge lines and a jagged snow cap
                        d = max(6, h * 2 // 5)
                        pygame.draw.polygon(o, shade(c, -20), [(ax, base - h), (x + 138, base + 8), (x + 100, base + 8)])
                        for ex, ey in ((ax + d // 2, base - h + d), (ax + d, base - h + d + 3)):
                            pygame.draw.line(o, shade(c, -30), (ex, ey), (ex + 22, base + 6))
                        cap = [(ax - d * 1.15, base - h + d), (ax - d * .7, base - h + d * .6), (ax - d * .35, base - h + d * .92),
                               (ax, base - h + d * .55), (ax + d * .4, base - h + d), (ax + d * .75, base - h + d * .62),
                               (ax + d * 1.2, base - h + d), (ax, base - h)]
                        pygame.draw.polygon(o, (244, 248, 255), cap)
                        pygame.draw.polygon(o, (196, 214, 240), [(ax, base - h), (ax + d * 1.2, base - h + d), (ax + d * .75, base - h + d * .62),
                                                                 (ax + d * .4, base - h + d), (ax, base - h + d * .55)])
                        pygame.draw.line(o, (255, 255, 255), (ax - 1, base - h + 1), (ax - d * .8, base - h + d - 1))
        if front is not None:
            for ex, ey, eh, el in erupts:             # lava goes over both ridges, so nothing hides the flows
                lava_peak(s, ex, ey, eh, el)
                lava_peak(front, ex, ey, eh, el)
                craters.append((ex, ey))
            front.fill((0, 0, 0, 0), (0, 88, W, VIEW.h - 88))
            _cache["front", 1] = front
            _cache["craters"] = craters
        for y in range(88, 200):
            t = ((y - 88) // 8) * 8 / 112
            pygame.draw.line(s, [int(far[i] + (ground[i] - far[i]) * min(1, t * 1.5)) for i in range(3)], (0, y), (W, y))
        if region == 1:                           # lava pools on the far ground
            pools = []
            for _ in range(11):
                x, y, w = rng.randrange(10, W - 10), rng.randrange(90, 108), rng.randrange(18, 44)
                if 330 < x < 640 and y > 96:
                    y = 92
                pygame.draw.ellipse(s, (110, 28, 30), (x - w // 2 - 2, y - 1, w + 4, 8))
                pygame.draw.ellipse(s, (255, 105, 35), (x - w // 2, y, w, 5))
                pygame.draw.ellipse(s, (255, 190, 70), (x - w // 4, y + 1, w // 2, 3))
                pools.append((x, y, w))
            _cache["pools"] = pools
        if region == 2:                           # snow drifts
            for _ in range(15):
                x, y, w = rng.randrange(0, W), rng.randrange(90, 110), rng.randrange(30, 74)
                pygame.draw.ellipse(s, (180, 200, 228), (x - w // 2, y + 2, w, 9))
                pygame.draw.ellipse(s, (236, 243, 253), (x - w // 2, y, w, 8))
        for x in range(4, W, 13):                 # tree line / rocks on the horizon
            y = 90 + rng.randrange(-2, 4)
            if region in (0, 2):
                hh = rng.randrange(9, 19)
                pine(s, x, y, hh, (20, 58, 46) if region == 0 else (95, 125, 165))
                if region == 2:
                    pygame.draw.polygon(s, (240, 246, 255), [(x - 3, y - hh + 5), (x, y - hh), (x + 3, y - hh + 5)])
                    pygame.draw.line(s, (240, 246, 255), (x - 5, y - hh // 3), (x - 2, y - hh // 3 - 1))
            else:
                h = rng.randrange(4, 13)
                spike = [(x - 7, y + 2), (x, y - h), (x + 7, y + 2)]
                pygame.draw.polygon(s, shade(far, -18), spike)
                if front is not None:                         # also over the near ridge, which is redrawn on top in play
                    front.set_clip(pygame.Rect(0, 0, W, 88))
                    pygame.draw.polygon(front, shade(far, -18), spike)
                    front.set_clip(None)
        if region == 0:                           # something is watching from the undergrowth
            for x, y in LURKERS:
                pygame.draw.ellipse(s, (18, 42, 38), (x - 4, y - 2, 11, 6))
                pygame.draw.ellipse(s, (18, 42, 38), (x - 4, y - 5, 8, 5))
                for ex in (x - 4, x + 2):
                    pygame.draw.polygon(s, (18, 42, 38), [(ex, y - 4), (ex + 1, y - 8), (ex + 2, y - 4)])
        for _ in range(380):
            x, y = rng.randrange(W), rng.randrange(96, 200)
            pygame.draw.line(s, shade(ground, rng.choice((25, -18))), (x, y), (x + (y % 3 == 0), y - 1 - (y - 96) // 45))
        for _ in range(26):                       # pebbles and flowers
            x, y = rng.randrange(W), rng.randrange(100, 196)
            c = rng.choice([(240, 220, 110), (230, 130, 150)]) if region == 0 else shade(ground, -40)
            pygame.draw.rect(s, c, (x, y, 3, 2))
        if region == 2:                           # footprints wander out of the pines... and stop for a moment
            pts = spline([(14, 98), (60, 104), (110, 100), (160, 108), (206, 104), (236, 111)], 7.0)
            for i, p in enumerate(pts):
                side = 2 if i % 2 else -2
                pygame.draw.rect(s, (150, 172, 205), (int(p.x), int(p.y) + side, 3, 2))
                pygame.draw.rect(s, (200, 216, 238), (int(p.x), int(p.y) + side - 1, 3, 1))
            ex, ey = int(pts[-1].x) + 8, int(pts[-1].y) + 3
            pygame.draw.rect(s, (236, 214, 84), (ex, ey, 4, 2))
            pygame.draw.rect(s, (210, 184, 60), (ex + 1, ey + 2, 2, 1))
        for rect in ((340, 96, 288, 70), (44, 170, 176, 28)):      # battle platforms
            r = pygame.Rect(rect)
            pygame.draw.ellipse(s, shade(ground, -50), r.move(0, 4))
            pygame.draw.ellipse(s, shade(ground, 22), r)
            pygame.draw.ellipse(s, shade(ground, -14), r.inflate(-8, -6).move(0, 2))
        _cache[key] = s
    return _cache[key]


LURKERS = [(58, 94), (207, 93), (366, 95), (470, 93), (580, 94)]
GEYSERS = [(96, 85, 7.3, 0.0), (318, 86, 9.1, 3.1), (548, 85, 8.2, 5.4)]      # x, base y, seconds between, offset


def ambient(s, region, t):
    """Drifting leaves / embers / snow / stars."""
    if region == 0:                               # eyes open and close in the undergrowth
        for i, (x, y) in enumerate(LURKERS):
            ph = (t * .33 + i * 1.7) % 4
            if ph < 1.3 and not (.55 < ph < .65):
                c = (255, 215, 80) if i % 2 == 0 else (235, 80, 70)
                s.fill(c, (x - 2, y - 4, 1, 1))
                s.fill(c, (x + 2, y - 4, 1, 1))
    if region == 1 and ("front", 1) in _cache:    # geysers erupt behind the near ridge
        for gx, gy, per, off in GEYSERS:
            p = ((t + off) % per) / 2.6
            if p >= 1:
                continue
            height = 52 * math.sin(math.pi * p) ** .8
            for j in range(30):
                f = (t * 2.2 + j * .137) % 1
                x, y = gx + math.sin(t * 9 + j * 2.1) * (1 + 3 * f), gy - f * height
                w = int(5 - 3 * f)
                s.fill((255, 235, 130) if f < .3 else (255, 150, 50) if f < .7 else (205, 70, 40), (int(x) - w // 2, int(y), w, w))
            for j in range(12):
                a = (t * 1.3 + j * .29) % 1
                x, y = gx + (j - 5.5) * 6 * a, gy - height * 1.05 * 4 * a * (1 - a) * (.6 + .08 * (j % 4))
                s.fill((255, 170, 60), (int(x), int(y), 2, 2))
            for j in range(6):                    # steam at the top
                f = (t * .8 + j * .17) % 1
                g = 150 + j * 12
                s.fill((g, g - 6, g), (int(gx + math.sin(t + j) * 8 * f), int(gy - height - f * 14), 3, 2))
        for i, (cx_, cy_) in enumerate(_cache.get("craters", ())):
            for j in range(3):
                f = (t * .8 + i * .31 + j * .33) % 1
                s.fill((255, 255 - int(110 * f), 60), (int(cx_ + math.sin(t * 2 + i + j * 2) * 6), int(cy_ - 8 - f * 26), 2 if f < .5 else 1, 2 if f < .5 else 1))
        s.blit(_cache["front", 1], (0, 0))
        for i, (x, y, w) in enumerate(_cache.get("pools", ())):
            if math.sin(t * 3 + i * 1.7) > .55:
                s.fill((255, 238, 150), (x - w // 4 + (i * 7) % (w // 2), y + 1 + i % 2, 2, 1))
    if region == 3:
        for i in range(30):
            x, y = (i * 89 + t * (4 + i % 9)) % W, (i * 53 + t * (i % 3)) % 150
            k = math.sin(t * (2 + i % 4) + i)
            if k > .7:
                draw_twinkle(s, int(x), int(y), 3 if k > .92 else 2, (220, 200, 255))
            else:
                s.fill((225, 215, 255), (int(x), int(y), 1 + i % 2, 1 + i % 2))
        rg = random.Random(int(t // 9))           # now and then a shooting star
        start = rg.uniform(0, 7.5)
        k = (t % 9 - start) / .7
        if rg.random() < .7 and 0 <= k <= 1:
            x0, y0 = rg.randrange(260, 640), rg.randrange(0, 60)
            for j in range(12):
                q = max(0, k - j * .035)
                col = int(255 * (1 - j / 12))
                s.fill((col, col, 255), (int(x0 - q * 150), int(y0 + q * 58), 2 if j < 4 else 1, 2 if j < 4 else 1))
        k = (t % 55) / 16                         # a small ship crosses the sky
        if k < 1:
            x, y = int(-20 + k * (W + 40)), int(38 + math.sin(t * .8) * 3)
            pygame.draw.polygon(s, (190, 200, 225), [(x - 7, y - 2), (x + 4, y - 2), (x + 9, y), (x + 4, y + 2), (x - 7, y + 2)])
            pygame.draw.polygon(s, (110, 120, 170), [(x - 7, y - 2), (x - 10, y - 5), (x - 5, y - 2)])
            pygame.draw.polygon(s, (110, 120, 170), [(x - 7, y + 2), (x - 10, y + 5), (x - 5, y + 2)])
            s.fill((120, 230, 255), (x + 1, y - 1, 3, 1))
            s.fill((255, 140, 60) if int(t * 14) % 2 else (255, 220, 110), (x - 12, y - 1, 4, 2))
            s.fill((255, 70, 70) if int(t * 2) % 2 else (90, 255, 140), (x - 2, y + 2, 1, 1))
        return
    color = [(185, 220, 110), (255, 160, 60), (245, 250, 255), (220, 190, 255)][region]
    for i in range(22):
        sx = (i * 137 + t * (8 + i % 7) * (-1 if region == 0 else 1)) % W
        fall = -1 if region in (1, 3) else 1
        sy = (i * 61 + t * fall * (12 + i % 9)) % VIEW.h
        pygame.draw.rect(s, color, (int(sx + math.sin(t + i) * 5), int(sy), 2, 2))
    if region == 2:
        for i in range(48):
            sx = (i * 97 + t * (14 + i % 6)) % W
            sy = (i * 43 + t * (10 + i % 8)) % VIEW.h
            z = 2 if i % 3 == 0 else 1
            s.fill((255, 255, 255) if i % 2 else (215, 232, 250), (int(sx + math.sin(t * 1.3 + i) * 4), int(sy), z, z))


def spline(pts, step=2.0):
    """A smooth line through every point (Catmull-Rom), sampled about every `step` pixels."""
    p = [pygame.Vector2(q) for q in pts]
    p = [p[0] * 2 - p[1]] + p + [p[-1] * 2 - p[-2]]
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        n = max(2, int(b.distance_to(c) / step))
        for i in range(n):
            t = i / n
            out.append((b * 2 + (c - a) * t + (a * 2 - b * 5 + c * 4 - d) * t * t
                        + (b * 3 - a - c * 3 + d) * t ** 3) / 2)
    return out + [p[-2]]


def road_points(n):
    """The road leading to node n (None for the first)."""
    if n == 0:
        return None
    if ("road", n) not in _cache:
        parent = NODES[n][5] if NODES[n][5] is not None else 0
        _cache["road", n] = spline([NODES[parent][2]] + ROADS.get(n, []) + [NODES[n][2]])
    return _cache["road", n]


def path_dir(n):
    """Unit direction the road travels as it passes through node n (in and out blended)."""
    d = pygame.Vector2(0, 0)
    pts = road_points(n) if n else None
    if pts and len(pts) > 6:
        d += (pts[-1] - pts[-6]).normalize()
    for m in range(n + 1, len(NODES)):
        if NODES[m][5] == n and NODES[m][1] == NODES[n][1]:
            nxt = road_points(m)
            if nxt and len(nxt) > 6:
                d += (nxt[6] - nxt[0]).normalize()
            break
    return d.normalize() if d.length() > .1 else pygame.Vector2(1, 0)


def lava_wet(p):
    return any(reg == 1 and p.distance_squared_to(w) < 13 * 13 for reg, pts in river_points() for w in pts)


def lava_mask(n):
    """Which points of road n cross the lava river: the road is drawn as stepping stones there, never as dirt."""
    if ("lava", n) not in _cache:
        _cache["lava", n] = [lava_wet(p) for p in road_points(n)]
    return _cache["lava", n]


def is_wet(x, y):
    """Rivers, the lava and Glass Lake: places the critters will not walk."""
    for reg, pts in river_points():
        if any((x - w.x) ** 2 + (y - w.y) ** 2 < 14 * 14 for w in pts):
            return True
    return ((x - 1212) / 49) ** 2 + ((y - 138) / 26) ** 2 < 1


def river_points():
    if "rivers" not in _cache:
        _cache["rivers"] = [(reg, spline(pts, 3.0)) for reg, pts in RIVERS]
    return _cache["rivers"]


def box(s, c, x, y, w, h, edge=(28, 20, 30)):
    pygame.draw.rect(s, edge, (x - 1, y - 1, w + 2, h + 2))
    pygame.draw.rect(s, c, (x, y, w, h))


def poly(s, c, pts, edge=(28, 20, 30)):
    pygame.draw.polygon(s, c, pts)
    pygame.draw.polygon(s, edge, pts, 1)


LANDMARK_ART = {8: "slag", 9: 8, 10: "smelter", 11: 9, 12: 10, 13: 11, 14: 12, 15: 13, 16: "icicle", 17: 14, 18: 15,
                19: "stair", 20: 16}     # which picture each map location uses


def draw_hub_hole(s, x, y, t):
    """Gargantua-style: a black shadow, a thin photon ring, the far side of the disk bent over and under it, and the near side streaking across."""
    for r in range(92, 28, -8):
        s.blit(soft_circle(r, (255, 140, 60) if r < 70 else (110, 90, 255), 9), (x - r, y - r))
    rings, segs = 16, 40
    near = []
    for j in range(rings):
        u = j / (rings - 1)
        r = 22 + u * 40                                              # inner gas orbits faster than the outer
        omega = 2.4 * (22 / r) ** 1.5
        heat = 1 - u
        base = (255, int(130 + 110 * heat), int(50 + 170 * heat * heat))
        prev = None
        for k in range(segs + 1):
            a = k * math.tau / segs
            ca, sa = math.cos(a), math.sin(a)
            tex = .5 + .5 * math.sin(a * 3 - t * omega + j * .8) * math.sin(a * 5 + t * omega * .6 - j * .5)
            beam = .55 + .45 * ca                                    # the side turning towards you is brighter
            lum = max(.3, min(1, (.62 + .6 * tex) * (.6 + .4 * ca) * (1.3 - .4 * u)))
            col = tuple(int(c * lum) for c in base)
            flat = (x + ca * r, y + sa * r * .15)
            if sa < 0:                                               # far side: the flat disk behind, plus its image bent over the top
                th = math.pi + (ca * .5 + .5) * math.pi
                R = 18 + u * 10
                lens = (x + math.cos(th) * R * 1.4, y + math.sin(th) * R)
                th2 = (ca * .5 + .5) * math.pi
                R2 = 15 + u * 6
                low = (x + math.cos(th2) * R2 * 1.35, y + math.sin(th2) * R2 * .9)
                if prev and prev[0]:
                    pygame.draw.line(s, col, prev[1], flat)
                    pygame.draw.line(s, col, prev[2], lens)
                    pygame.draw.line(s, tuple(int(c * .55) for c in col), prev[3], low)
                prev = (True, flat, lens, low)
            else:
                if prev and not prev[0]:
                    near.append((col, prev[1], flat))
                prev = (False, flat, None, None)
                near.append((col, flat, flat)) if k == 0 else None
    pygame.draw.circle(s, (2, 1, 6), (x, y), 16)                        # the shadow
    glow = 200 + int(math.sin(t * 2.2) * 40)
    pygame.draw.circle(s, (glow, int(glow * .88), int(glow * .65)), (x, y), 17, 1)       # the photon ring
    pygame.draw.circle(s, (255, 235, 200), (x, y), 18, 1)
    for j in range(rings):                                              # near side of the disk, drawn over the shadow
        u = j / (rings - 1)
        r = 22 + u * 40
        omega = 2.4 * (22 / r) ** 1.5
        heat = 1 - u
        base = (255, int(130 + 110 * heat), int(50 + 170 * heat * heat))
        pts = []
        for k in range(segs // 2 + 1):
            a = k * math.pi / (segs // 2)
            ca, sa = math.cos(a), math.sin(a)
            tex = .5 + .5 * math.sin(a * 3 - t * omega + j * .8) * math.sin(a * 5 + t * omega * .6 - j * .5)
            lum = max(.3, min(1, (.62 + .6 * tex) * (.6 + .4 * ca) * (1.3 - .4 * u)))
            pts.append((x + ca * r, y + sa * r * .15, tuple(int(c * lum) for c in base)))
        for p0, p1 in zip(pts, pts[1:]):
            pygame.draw.line(s, p0[2], p0[:2], p1[:2])
    for i in range(14):                                                                # matter spiralling in
        q = (t * .22 + i / 14) % 1
        r = 74 - q * 50
        a = i * 1.7 + t * (1.0 + q * 3.5)
        gx, gy = x + math.cos(a) * r, y + math.sin(a) * r * .18
        if math.sin(a) > 0 or abs(gx - x) > 17:
            s.fill((255, int(210 - 90 * q), int(120 - 60 * q)), (int(gx), int(gy), 2, 1))
    k = (t * .2) % 1                                                                   # a slow lens flare sweeping the disk
    if k < .3:
        draw_twinkle(s, int(x - 62 + k / .3 * 124), y, int(6 * math.sin(k / .3 * math.pi)) + 1, (255, 245, 220))


def oblique_gate(s, x, y, d, style):
    """An arch standing across the road, seen at an angle: its two pillars straddle the path and the span runs obliquely over it."""
    d = d or pygame.Vector2(1, 0)
    n = pygame.Vector2(-d.y, d.x)
    side = 1 if d.x >= 0 else -1
    off = pygame.Vector2(n.x * 12 + side * 15, n.y * 7 + 2)      # foot of the far pillar relative to the node, mirrored for the near one
    far, near = pygame.Vector2(x, y) - off, pygame.Vector2(x, y) + off
    stone, edge, lit, glow = style["stone"], style["edge"], style["lit"], style.get("glow")
    h = style.get("h", 36)
    top = lambda p, hh: (p.x, p.y - hh)
    # shadow under the span, then the far pillar, the arch, the near pillar
    pygame.draw.ellipse(s, (0, 0, 0, 50) if s.get_flags() & pygame.SRCALPHA else edge, (x - 14, y - 2, 28, 8))
    for p, w, hh in ((far, 6, h - 3), (near, 8, h)):
        pygame.draw.rect(s, edge, (p.x - w // 2 - 1, p.y - hh - 1, w + 2, hh + 2))
        pygame.draw.rect(s, stone, (p.x - w // 2, p.y - hh, w, hh))
        pygame.draw.line(s, lit, (p.x - w // 2 + 1, p.y - hh + 1), (p.x - w // 2 + 1, p.y - 2))
        if style.get("moss"):
            for k in range(5):
                s.fill((84, 150, 62), (p.x - w // 2 + (k * 3) % w, p.y - hh + 2 + k * 6, 3, 3))
        if glow:
            s.fill(glow, (p.x - 1, p.y - hh // 2, 2, 6))
    a0, a1 = pygame.Vector2(top(far, h - 3)), pygame.Vector2(top(near, h))
    for lw, col in ((9, edge), (6, stone), (2, lit)):
        pts = [a0 + (a1 - a0) * u - pygame.Vector2(0, math.sin(u * math.pi) * 10) for u in [i / 12 for i in range(13)]]
        pygame.draw.lines(s, col, False, pts, lw)
    if style.get("moss"):
        for u in (.2, .45, .7):                                    # vines hanging from the span
            p = a0 + (a1 - a0) * u - pygame.Vector2(0, math.sin(u * math.pi) * 10)
            pygame.draw.line(s, (70, 130, 55), p + (0, 3), p + (1, 11), 1)
            s.fill((100, 170, 70), (int(p.x), int(p.y) + 10, 2, 2))
    if style.get("icicles"):
        for u in (.15, .3, .45, .6, .75, .9):
            p = a0 + (a1 - a0) * u - pygame.Vector2(0, math.sin(u * math.pi) * 10)
            L = 6 + int(abs(math.sin(u * 9)) * 9)
            poly(s, (205, 235, 255), [(p.x - 2, p.y + 3), (p.x + 2, p.y + 3), (p.x, p.y + 3 + L)], (60, 90, 140))
    if style.get("torches"):                                      # braziers at the foot of each pillar
        for p in (far, near):
            box(s, (60, 44, 66), int(p.x) - 3, int(p.y) - 3, 6, 5)


GATE_STYLES = {"moss": dict(stone=(150, 148, 150), edge=(40, 28, 34), lit=(190, 188, 186), moss=True, h=34),
               "obsidian": dict(stone=(44, 32, 62), edge=(18, 12, 28), lit=(150, 110, 200), glow=(255, 120, 50), torches=True, h=40),
               "ice": dict(stone=(170, 215, 245), edge=(60, 90, 140), lit=(240, 252, 255), icicles=True, h=38)}


def draw_landmark(s, n, x, y, d=None):
    """Something at each location that matches its name, drawn around the node marker."""
    art = LANDMARK_ART.get(n, n)
    stone, dark, wood, snow = (150, 148, 150), (40, 28, 34), (128, 86, 52), (242, 248, 255)
    if art == 0:                                     # fenced yard with straw dummies
        pygame.draw.ellipse(s, (170, 140, 92), (x - 36, y - 22, 72, 32))
        for fx in range(x - 38, x + 39, 9):
            box(s, wood, fx, y - 27, 2, 10)
        pygame.draw.line(s, wood, (x - 38, y - 23), (x + 40, y - 23), 2)
        for dx in (-25, 25):
            box(s, wood, x + dx - 1, y - 14, 2, 17)
            box(s, wood, x + dx - 7, y - 11, 14, 2)
            box(s, (225, 190, 95), x + dx - 4, y - 10, 8, 9)
            pygame.draw.circle(s, (235, 205, 120), (x + dx, y - 15), 4)
            pygame.draw.circle(s, (200, 60, 50), (x + dx, y - 6), 2)
        box(s, (190, 120, 70), 52, 78, 22, 16)                         # the trainer's hut
        poly(s, (150, 60, 50), [(48, 79), (63, 66), (78, 79)])
        box(s, (80, 70, 70), 58, 66, 4, 8)
        box(s, dark, 59, 85, 6, 9)
    elif art == 1:                                   # old mossy gate, standing across the road
        oblique_gate(s, x, y, d, GATE_STYLES["moss"])
        for dx, dy in ((-30, 8), (28, -10), (-24, -14)):          # fallen stones and wildflowers around it
            box(s, (132, 130, 132), x + dx, y + dy, 5, 3)
            s.fill((240, 225, 110), (x + dx + 6, y + dy - 2, 2, 2))
    elif art == 2:                                   # wolf den
        poly(s, (112, 104, 96), [(x - 40, y - 6), (x - 34, y - 26), (x - 20, y - 36), (x - 4, y - 28), (x + 2, y - 8)])
        poly(s, (138, 130, 118), [(x - 32, y - 25), (x - 20, y - 35), (x - 10, y - 29), (x - 22, y - 24)])
        pygame.draw.ellipse(s, dark, (x - 31, y - 21, 20, 22))
        pygame.draw.rect(s, (112, 104, 96), (x - 36, y - 6, 32, 5))
        for ex in (x - 25, x - 18):
            s.fill((255, 220, 70), (ex, y - 15, 2, 2))
        for dx, dy in ((12, -16), (20, -10), (27, -18), (35, -12)):
            pygame.draw.circle(s, (70, 52, 40), (x + dx, y + dy), 2)
            for t in (-2, 0, 2):
                s.fill((70, 52, 40), (x + dx + t, y + dy - 4, 1, 1))
    elif art == 3:                                   # bog hollow: murky pools, reeds, dead stump
        for dx, dy, w, h in ((-40, -18, 30, 13), (12, -26, 30, 12), (14, -4, 24, 10), (-34, -33, 20, 9)):
            pygame.draw.ellipse(s, (42, 62, 44), (x + dx - 1, y + dy - 1, w + 2, h + 2))
            pygame.draw.ellipse(s, (84, 110, 62), (x + dx, y + dy, w, h))
            pygame.draw.circle(s, (120, 175, 80), (x + dx + w // 3, y + dy + h // 2), 2)
        for dx, dy in ((-38, -12), (-14, -18), (38, -20), (10, -22), (30, 2)):
            for k in (-3, 0, 3):
                pygame.draw.line(s, (150, 165, 80), (x + dx + k, y + dy), (x + dx + k * 2, y + dy - 10))
            box(s, (110, 70, 40), x + dx - 1, y + dy - 12, 2, 4)
        box(s, (92, 76, 60), x - 4, y - 36, 7, 15)
        pygame.draw.line(s, (92, 76, 60), (x, y - 30), (x + 8, y - 39), 3)
    elif art == 4:                                   # a stone bridge over the river
        deck = pygame.Rect(x - 34, y - 12, 68, 22)
        box(s, (168, 156, 140), *deck)
        for k in range(deck.x + 3, deck.right - 3, 8):
            pygame.draw.line(s, (128, 116, 104), (k, deck.y + 3), (k, deck.bottom - 4))
        for ry in (deck.y - 6, deck.bottom - 2):
            pygame.draw.line(s, (112, 100, 92), (deck.x, ry + 5), (deck.right - 1, ry + 5), 3)
            for k in range(deck.x, deck.right, 11):
                box(s, stone, k, ry, 4, 7)
        pygame.draw.arc(s, dark, (x - 16, y + 7, 32, 18), 0, math.pi, 3)
        box(s, wood, x - 44, y - 32, 3, 18)
        poly(s, (120, 90, 55), [(x - 46, y - 34), (x - 36, y - 40), (x - 32, y - 33), (x - 41, y - 29)])
    elif art == 5:                                   # bramble throne
        for side in (-1, 1):
            for k, (dx, h) in enumerate(((24, 30), (33, 22), (41, 13))):
                tip = (x + side * (dx + 6), y - h + 4)
                pygame.draw.lines(s, (38, 56, 30), False, [(x + side * dx, y + 8), (x + side * (dx + 9), y - h // 2), tip], 5)
                pygame.draw.lines(s, (92, 126, 54), False, [(x + side * dx, y + 8), (x + side * (dx + 9), y - h // 2), tip], 3)
                for ty in (y - 2, y - h // 2 - 4):
                    s.fill((228, 215, 160), (x + side * (dx + 9), ty, 2, 2))
        for dx, dy in ((-34, -24), (36, -16), (-44, -6)):
            pygame.draw.circle(s, (215, 60, 105), (x + dx, y + dy), 3)
    elif art == 6:                                   # a pass cut between two cliffs
        for side in (-1, 1):
            base = y + (14 if side > 0 else -10)
            cx = x + side * 26
            poly(s, (96, 54, 52), [(cx - 18, base), (cx - 8, base - 30), (cx + 1, base - 24), (cx + 7, base - 34), (cx + 17, base)])
            poly(s, (140, 82, 66), [(cx - 17, base - 1), (cx - 8, base - 29), (cx - 5, base - 14)])
    elif art == 7:                                   # chapel under falling ash, with its bell on show
        box(s, (122, 112, 114), x - 36, y - 36, 32, 25)                # nave
        for k in range(x - 34, x - 6, 6):
            s.fill((100, 92, 96), (k, y - 34, 1, 21))
        poly(s, (70, 48, 54), [(x - 39, y - 35), (x - 20, y - 50), (x + 1, y - 35)])
        box(s, (122, 112, 114), x - 19, y - 56, 14, 22)                # bell tower
        box(s, (28, 20, 30), x - 16, y - 53, 8, 11)                    # the belfry opening
        pygame.draw.polygon(s, (230, 185, 70), [(x - 14, y - 51), (x - 10, y - 51), (x - 9, y - 44), (x - 15, y - 44)])
        s.fill((120, 80, 30), (x - 13, y - 43, 2, 2))
        poly(s, (70, 48, 54), [(x - 21, y - 55), (x - 12, y - 69), (x - 3, y - 55)])
        pygame.draw.line(s, (225, 215, 200), (x - 12, y - 77), (x - 12, y - 69))
        pygame.draw.line(s, (225, 215, 200), (x - 15, y - 74), (x - 9, y - 74))
        box(s, dark, x - 26, y - 24, 8, 13)                            # door, with steps
        pygame.draw.arc(s, (60, 46, 50), (x - 27, y - 28, 10, 9), 0, math.pi, 2)
        for st in range(3):
            box(s, (150, 140, 140), x - 29 + st, y - 11 + st * 2, 14 - st * 2, 2)
        for dx in (-33, -8):                                           # stained windows
            box(s, (60, 40, 70), x + dx - 1, y - 32, 5, 9)
            s.fill((255, 150, 60), (x + dx, y - 31, 3, 7))
        for dx in (14, 26, 36):                                        # leaning gravestones
            box(s, stone, x + dx, y - 18 + dx % 5, 5, 9)
            s.fill((90, 86, 90), (x + dx + 2, y - 15 + dx % 5, 1, 4))
    elif art == 8:                                   # the ford itself: a basalt landing in the lava, the road becomes stones on either side
        pygame.draw.ellipse(s, (40, 18, 18), (x - 21, y - 9, 42, 20))
        pygame.draw.ellipse(s, (255, 120, 40), (x - 23, y - 4, 46, 17))
        pygame.draw.ellipse(s, (98, 78, 80), (x - 18, y - 8, 36, 15))
        pygame.draw.ellipse(s, (140, 116, 110), (x - 14, y - 7, 24, 7))
        for dx, dy, r in ((-30, 12, 4), (26, -12, 4), (4, -20, 3), (30, 14, 3)):
            pygame.draw.ellipse(s, (40, 18, 18), (x + dx - r - 1, y + dy - r // 2 - 1, r * 2 + 2, r + 3))
            pygame.draw.ellipse(s, (105, 84, 84), (x + dx - r, y + dy - r // 2, r * 2, r + 1))
        box(s, (60, 44, 44), x - 31, y - 25, 3, 20)                      # a warning post with a hanging marker
        poly(s, (190, 70, 50), [(x - 34, y - 26), (x - 22, y - 26), (x - 28, y - 18)])
    elif art == 9:                                   # obsidian gate
        oblique_gate(s, x, y, d, GATE_STYLES["obsidian"])
    elif art == 10:                                  # the tyrant's forge
        for dx, h in ((22, 38), (-31, 30)):
            box(s, (82, 56, 60), x + dx, y - h, 11, h - 4)
            box(s, (120, 78, 70), x + dx - 2, y - h, 15, 4)
        box(s, (96, 62, 62), x + 28, y - 22, 24, 24)
        pygame.draw.ellipse(s, (255, 130, 40), (x + 33, y - 12, 14, 16))
        pygame.draw.ellipse(s, (255, 220, 90), (x + 36, y - 7, 8, 9))
        box(s, (70, 70, 84), x - 50, y - 9, 18, 5)
        box(s, (70, 70, 84), x - 45, y - 4, 8, 8)
        pygame.draw.line(s, (150, 150, 165), (x - 49, y - 9), (x - 34, y - 9))
    elif art == 11:                                  # the white road: way posts and lanterns
        for dx, dy in ((-28, -4), (-10, -24), (22, -20), (34, 6)):
            box(s, (88, 70, 62), x + dx, y + dy - 12, 2, 14)
            box(s, (255, 218, 110), x + dx - 2, y + dy - 17, 6, 5)
            s.fill(snow, (x + dx - 3, y + dy - 19, 8, 2))
    elif art == 12:                                  # glass lake
        pygame.draw.ellipse(s, (96, 140, 188), (x - 47, y - 30, 94, 48))
        pygame.draw.ellipse(s, (160, 208, 238), (x - 44, y - 28, 88, 43))
        pygame.draw.ellipse(s, (198, 232, 250), (x - 32, y - 23, 50, 22))
        for a, b in (((-34, -8), (-18, -18)), ((16, 4), (32, -9)), ((-12, 6), (-2, -4))):
            pygame.draw.line(s, (248, 253, 255), (x + a[0], y + a[1]), (x + b[0], y + b[1]))
        pygame.draw.lines(s, (112, 158, 200), False, [(x + 10, y - 26), (x + 17, y - 18), (x + 13, y - 12), (x + 24, y - 6)])
    elif art == 13:                                  # howling peak with a lone wolf
        poly(s, (96, 118, 164), [(x - 46, y), (x - 8, y - 66), (x + 36, y)])
        poly(s, (128, 150, 194), [(x - 45, y - 1), (x - 8, y - 65), (x - 12, y - 1)])
        poly(s, snow, [(x - 22, y - 42), (x - 8, y - 66), (x + 8, y - 42), (x, y - 47), (x - 8, y - 39), (x - 14, y - 47)])
        w = (36, 36, 54)                                 # a lone wolf on a ledge, head thrown back to howl
        wx, wy = x + 16, y - 20
        pygame.draw.ellipse(s, (150, 170, 205), (wx - 9, wy + 7, 20, 4))
        pygame.draw.ellipse(s, w, (wx - 7, wy, 13, 8))                    # body
        pygame.draw.polygon(s, w, [(wx + 3, wy + 2), (wx + 8, wy - 6), (wx + 11, wy - 12), (wx + 14, wy - 11), (wx + 10, wy - 5), (wx + 7, wy + 4)])   # neck and raised muzzle
        pygame.draw.polygon(s, w, [(wx + 8, wy - 7), (wx + 9, wy - 12), (wx + 11, wy - 8)])                                                       # ear
        for lx in (-5, -2, 2, 4):
            pygame.draw.line(s, w, (wx + lx, wy + 6), (wx + lx, wy + 9))
        pygame.draw.polygon(s, w, [(wx - 7, wy + 2), (wx - 13, wy + 6), (wx - 12, wy + 8), (wx - 6, wy + 5)])                                    # tail
    elif art == 14:                                  # frosted keep
        box(s, (140, 158, 190), x - 28, y - 32, 56, 26)
        for dx in (-36, 24):
            box(s, (160, 178, 208), x + dx, y - 46, 12, 44)
            poly(s, (70, 92, 150), [(x + dx - 2, y - 45), (x + dx + 6, y - 60), (x + dx + 14, y - 45)])
            box(s, (255, 218, 120), x + dx + 4, y - 36, 4, 6)
        for k in range(x - 26, x + 24, 10):
            box(s, (140, 158, 190), k, y - 38, 6, 6)
            s.fill(snow, (k - 1, y - 39, 8, 2))
        box(s, dark, x - 7, y - 20, 14, 14)
    elif art == 15:                                  # frozen court: ice pillars and banners
        for side in (-1, 1):
            for dx, h in ((24, 42), (35, 29), (45, 17)):
                cx = x + side * dx
                poly(s, (150, 205, 245), [(cx - 4, y + 6), (cx - 4, y - h + 7), (cx, y - h), (cx + 4, y - h + 7), (cx + 4, y + 6)],
                     (60, 90, 140))
                pygame.draw.line(s, (240, 252, 255), (cx - 2, y - h + 8), (cx - 2, y + 3))
            box(s, (60, 80, 170), x + side * 29 - 3, y - 24, 6, 14)
            s.fill((210, 235, 255), (x + side * 29 - 1, y - 20, 2, 4))
    elif art == "slag":                            # slag falling in glowing ropes
        for dx, h in ((-24, 30), (-8, 38), (10, 26), (26, 34)):
            box(s, (60, 40, 46), x + dx - 4, y - h, 8, h)
            pygame.draw.line(s, (255, 150, 50), (x + dx, y - h + 3), (x + dx, y - 3), 2)
            s.fill((255, 230, 120), (x + dx - 1, y - 6, 3, 3))
        pygame.draw.ellipse(s, (255, 120, 40), (x - 30, y - 2, 60, 10))
    elif art == "smelter":                         # a row of squat furnaces
        for dx in (-26, 0, 26):
            box(s, (92, 66, 66), x + dx - 9, y - 22, 18, 22)
            box(s, (70, 48, 52), x + dx - 3, y - 36, 6, 14)
            s.fill((255, 140, 40), (x + dx - 4, y - 12, 8, 7))
            s.fill((255, 220, 110), (x + dx - 2, y - 10, 4, 3))
    elif art == "icicle":                          # an ice arch dripping with icicles, across the road
        oblique_gate(s, x, y, d, GATE_STYLES["ice"])
        for dx, dy in ((-26, -6), (30, 4), (-14, 12)):
            poly(s, (205, 235, 255), [(x + dx - 3, y + dy), (x + dx, y + dy - 9), (x + dx + 3, y + dy)], (60, 90, 140))
    elif art == "stair":                           # floating steps climbing into the stars
        for i, (dx, dy, w) in enumerate(((-26, 12, 10), (-6, 2, 9), (14, -8, 8), (30, -18, 7))):
            platform(s, x + dx, y + dy, w)
    elif art == HOLE_NODE:                         # the Black Hole is drawn live, nothing sits behind it
        pass
    else:                                          # the sky throne on its own rock
        poly(s, (74, 52, 112), [(x - 46, y + 6), (x + 46, y + 6), (x + 26, y + 20), (x + 8, y + 38), (x - 14, y + 24), (x - 34, y + 18)])
        pygame.draw.ellipse(s, (150, 118, 200), (x - 46, y - 3, 92, 18))
        for side in (-1, 1):
            cx = x + side * 34
            box(s, (200, 188, 235), cx - 3, y - 36, 6, 40)
            poly(s, (255, 220, 100), [(cx - 5, y - 36), (cx, y - 48), (cx + 5, y - 36)])
        pygame.draw.arc(s, (255, 220, 120), (x - 34, y - 54, 68, 52), 0, math.pi, 3)


def landmark_extras(s, n, x, y):
    """Small still details layered on each location: props that tell its story."""
    art = LANDMARK_ART.get(n, n)
    wood, stone = (128, 86, 52), (150, 148, 150)
    if art == 0:                                     # training yard: weapon rack, hay bale, pennants
        box(s, wood, x - 8, y + 6, 16, 2)
        for k in range(3):
            pygame.draw.line(s, (170, 170, 185), (x - 5 + k * 5, y + 6), (x - 7 + k * 5, y - 4), 1)
        pygame.draw.ellipse(s, (200, 170, 80), (x + 30, y + 4, 14, 9))
        pygame.draw.line(s, (150, 120, 55), (x + 32, y + 8), (x + 42, y + 8))
        pygame.draw.line(s, wood, (x - 38, y - 27), (x - 38, y - 38), 2)
        poly(s, (200, 60, 50), [(x - 38, y - 38), (x - 28, y - 35), (x - 38, y - 32)])
    elif art == 2:                                   # wolf den: bones and paw prints
        for dx, dy in ((-30, 6), (-22, 9), (-14, 5)):
            pygame.draw.line(s, (225, 220, 205), (x + dx, y + dy), (x + dx + 5, y + dy - 2), 2)
        pygame.draw.circle(s, (225, 220, 205), (x - 8, y + 8), 3)
        s.fill((40, 30, 30), (x - 9, y + 7, 1, 2)); s.fill((40, 30, 30), (x - 7, y + 7, 1, 2))
        for k in range(4):
            s.fill((90, 76, 64), (x + 6 + k * 6, y + 6 + (k % 2) * 3, 2, 2))
    elif art == 3:                                   # bog: lily pads, stepping stones, cattails
        for dx, dy in ((-30, -14), (22, -22), (22, -2), (-28, -30)):
            pygame.draw.ellipse(s, (66, 140, 70), (x + dx, y + dy, 7, 4))
            s.fill((250, 200, 230), (x + dx + 3, y + dy - 1, 2, 2))
        for dx, dy in ((-12, -16), (0, -12), (-4, -4), (6, -18)):
            pygame.draw.ellipse(s, (110, 106, 98), (x + dx, y + dy, 8, 4))
            pygame.draw.line(s, (150, 146, 138), (x + dx + 1, y + dy + 1), (x + dx + 5, y + dy + 1))
    elif art == 4:                                   # bridge: lantern posts, a fishing basket
        for dx in (-34, 32):
            box(s, wood, x + dx, y - 22, 2, 14)
            box(s, (255, 214, 110), x + dx - 2, y - 27, 6, 5)
        pygame.draw.ellipse(s, (170, 130, 70), (x + 38, y + 4, 10, 7))
        pygame.draw.line(s, (110, 80, 44), (x + 38, y + 7), (x + 48, y + 7))
    elif art == 5:                                   # thorn throne: the seat itself, with a crown-shaped gap
        for dx in (-9, 0, 9):
            pygame.draw.line(s, (38, 56, 30), (x + dx, y + 4), (x + dx // 2, y - 20 - abs(dx)), 4)
            pygame.draw.line(s, (92, 126, 54), (x + dx, y + 4), (x + dx // 2, y - 20 - abs(dx)), 2)
        box(s, (70, 52, 40), x - 10, y - 4, 20, 8)
        for dx in (-9, 9):
            s.fill((228, 215, 160), (x + dx, y - 12, 2, 2))
    elif art == 6:                                   # cinder pass: glowing cracks and fallen rock
        for dx, dy in ((-26, -10), (28, 2), (-30, 10)):
            pygame.draw.lines(s, (255, 130, 40), False, [(x + dx, y + dy), (x + dx + 4, y + dy + 3), (x + dx + 2, y + dy + 6)], 1)
        for dx, dy in ((-8, 8), (6, -8), (12, 12)):
            pygame.draw.ellipse(s, (96, 54, 52), (x + dx, y + dy, 6, 4))
    elif art == "slag":                              # slag run: a cooling pool and a cart
        pygame.draw.ellipse(s, (255, 130, 40), (x - 18, y + 6, 36, 8))
        pygame.draw.ellipse(s, (255, 200, 90), (x - 10, y + 7, 20, 4))
        box(s, (70, 56, 60), x + 30, y - 6, 12, 8)
        pygame.draw.circle(s, (30, 22, 26), (x + 33, y + 3), 2); pygame.draw.circle(s, (30, 22, 26), (x + 40, y + 3), 2)
    elif art == "smelter":                           # smelter's row: stacked ingots and a cart
        for k in range(3):
            for j in range(3 - k):
                box(s, (170, 150, 130), x + 34 + j * 7 + k * 3, y - 4 - k * 4, 6, 4)
        box(s, (92, 62, 44), x - 44, y - 2, 12, 8)
        pygame.draw.circle(s, (30, 22, 26), (x - 41, y + 7), 2); pygame.draw.circle(s, (30, 22, 26), (x - 35, y + 7), 2)
    elif art == 10:                                  # tyrant's forge: anvil, tongs, coal pile
        box(s, (60, 60, 72), x - 8, y + 4, 16, 4)
        box(s, (84, 84, 98), x - 10, y, 20, 5)
        poly(s, (84, 84, 98), [(x + 10, y), (x + 18, y + 1), (x + 10, y + 4)])
        for k in range(5):
            s.fill((40, 34, 38), (x - 20 + k * 3, y + 10 - k % 2, 3, 3))
        s.fill((255, 130, 40), (x - 18, y + 9, 2, 2))
    elif art == 11:                                  # white road: a snow-capped milestone
        box(s, (170, 180, 200), x - 4, y + 4, 9, 12)
        s.fill(snow_col(), (x - 5, y + 3, 11, 3))
    elif art == 12:                                  # glass lake: cracks and a frozen reed bundle
        for a, b in (((-30, 0), (-22, 6)), ((10, 8), (24, 4))):
            pygame.draw.line(s, (255, 255, 255), (x + a[0], y + a[1]), (x + b[0], y + b[1]))
        for dx in (-40, -36, 38):
            pygame.draw.line(s, (214, 238, 252), (x + dx, y + 8), (x + dx + 1, y - 4), 1)
    elif art == 13:                                  # howling peak: pine stands and a cairn
        for dx in (-54, 40, 46):
            poly(s, (40, 88, 80), [(x + dx - 6, y), (x + dx, y - 20), (x + dx + 6, y)], (20, 50, 52))
            s.fill(snow_col(), (x + dx - 3, y - 11, 6, 2))
    elif art == 14:                                  # rime keep: portcullis, arrow slits and a standard
        for k in range(5):
            pygame.draw.line(s, (60, 70, 100), (x - 5 + k * 3, y - 19), (x - 5 + k * 3, y - 7), 1)
        pygame.draw.line(s, (200, 200, 220), (x + 30, y - 60), (x + 30, y - 72), 1)       # a pole on the right tower's roof
    elif art == 15:                                  # frozen court: an empty ice dais
        pygame.draw.ellipse(s, (96, 146, 200), (x - 14, y - 4, 28, 12))
        pygame.draw.ellipse(s, (190, 228, 250), (x - 12, y - 6, 24, 9))
        poly(s, (160, 210, 245), [(x - 4, y - 6), (x - 4, y - 18), (x, y - 22), (x + 4, y - 18), (x + 4, y - 6)], (60, 90, 140))
    elif art == "stair":                             # starlit stair: a floating lantern on each step
        for dx, dy in ((-6, 2), (30, -18)):
            s.fill((255, 240, 180), (x + dx, y + dy - 8, 3, 4))
    return


BOSS_SITES = (5, 12, 18)


def _pulse(t, period, phase, lo=0.0):
    """0..1 swell that rests at `lo` between beats."""
    v = math.sin((t / period + phase) * math.tau)
    return max(lo, v) ** 2 if v > 0 else lo


def draw_boss_site(s, n, x, y, t):
    """Animated sites for the Thorn Throne (vines breathe), Tyrant's Forge (chimneys squash then roar) and Frozen Court (crystals grow unevenly)."""
    if n == 5:
        for side in (-1, 1):
            for k, (dx, h) in enumerate(((24, 30), (33, 22), (41, 13))):
                period = 5.5 + k * 1.3 + (side > 0) * .9
                sw = .5 - .5 * math.cos((t / period + k * .27 + (side > 0) * .4) * math.tau)       # 0..1..0, slow in and out
                g = .72 + .5 * sw                                                                   # the vine reaches out, then curls back
                hh = h * g
                lean = (dx + 9) + 5 * (g - 1) * 2
                base = (x + side * dx, y + 8)
                mid = (x + side * lean, y - hh / 2)
                tip = (x + side * (lean - 3 + 6 * (1 - g) * -1), y - hh + 4)
                pygame.draw.lines(s, (38, 56, 30), False, [base, mid, tip], 5)
                pygame.draw.lines(s, (92, 126, 54), False, [base, mid, tip], 3)
                for ty in (y - 2, mid[1] - 4):
                    s.fill((228, 215, 160), (int(mid[0]), int(ty), 2, 2))
                if sw > .8:                                            # a new bud opens at full stretch
                    s.fill((215, 60, 105), (int(tip[0]) - 1, int(tip[1]) - 2, 3, 3))
        for dx, dy in ((-34, -24), (36, -16), (-44, -6)):
            pygame.draw.circle(s, (215, 60, 105), (x + dx, y + dy), 3)
        landmark_extras(s, 5, x, y)
    elif n == 12:
        for dx, h, off in ((22, 38, 0.0), (-31, 30, 3.4)):
            u = (t + off) % 7.0
            if u < .55:
                sc = 1 - .07 * math.sin(u / .55 * math.pi)                      # a small squat
            elif u < 1.4:
                sc = 1 + .06 * math.sin((u - .55) / .85 * math.pi)              # then it springs up
            else:
                sc = 1.0
            hh = int(h * sc)
            box(s, (82, 56, 60), x + dx, y - hh, 11, hh - 4)
            box(s, (120, 78, 70), x + dx - 2, y - hh, 15, 4)
            if .55 <= u < 2.2:                                                  # flame jets out of the stack, smoke follows
                k = (u - .55) / 1.65
                fh = int((14 + 6 * math.sin(t * 20)) * (1 - k * .7))
                cx = x + dx + 5
                pygame.draw.polygon(s, (255, 110, 40), [(cx - 5, y - hh), (cx, y - hh - fh), (cx + 5, y - hh)])
                pygame.draw.polygon(s, (255, 220, 100), [(cx - 2, y - hh), (cx, y - hh - fh * .7), (cx + 2, y - hh)])
            if .7 <= u < 4.5:
                for i in range(5):
                    k = ((u - .7) * .35 + i / 5) % 1
                    g = int(200 - 90 * k)
                    pygame.draw.circle(s, (g, g, g + 8), (int(x + dx + 5 + math.sin(k * 5 + i) * 4 + k * 8), int(y - hh - 4 - k * 36)),
                                       max(1, int(2 + 4 * k)))
        box(s, (96, 62, 62), x + 28, y - 22, 24, 24)
        fl = 1 + .12 * math.sin(t * 9)
        pygame.draw.ellipse(s, (255, 130, 40), (x + 33, y - 12 - int(2 * fl), 14, int(16 * fl)))
        pygame.draw.ellipse(s, (255, 220, 90), (x + 36, y - 7, 8, 9))
        box(s, (70, 70, 84), x - 50, y - 9, 18, 5)
        box(s, (70, 70, 84), x - 45, y - 4, 8, 8)
        pygame.draw.line(s, (150, 150, 165), (x - 49, y - 9), (x - 34, y - 9))
        landmark_extras(s, 12, x, y)
    elif n == 18:
        crystals = [(-24, 42, 7.0, .0), (-35, 29, 8.5, .35), (-45, 17, 6.2, .7), (24, 42, 9.0, .55), (35, 29, 6.7, .1), (45, 17, 7.8, .8)]
        for side in (-1, 1):
            box(s, (60, 80, 170), x + side * 29 - 3, y - 24, 6, 14)
            s.fill((210, 235, 255), (x + side * 29 - 1, y - 20, 2, 4))
        for dx, h, period, ph in crystals:
            grow = _pulse(t, period, ph)                                         # only part of each cycle: others rest while one grows
            hh = h * (1 + .42 * grow)
            w = 4 + int(grow * 1.5)
            cx = x + dx
            poly(s, (150, 205, 245), [(cx - w, y + 6), (cx - w, y - hh + 7), (cx, y - hh), (cx + w, y - hh + 7), (cx + w, y + 6)], (60, 90, 140))
            pygame.draw.line(s, (240, 252, 255), (cx - 2, y - hh + 8), (cx - 2, y + 3))
            q = (t * .45 + ph) % 1                                                # a glint slides up each crystal
            gy = y + 3 - q * (hh - 6)
            s.fill((255, 255, 255), (cx - 1, int(gy), 2, 3))
            if grow > .55:
                draw_twinkle(s, cx, int(y - hh - 2), 3, (255, 255, 255))
        landmark_extras(s, 18, x, y)


def snow_col():
    return (242, 248, 255)


def map_ambient(s, cam, t, visible):
    """Tiny moving details around the landmarks: frogs, fireflies, sparks, drips, flags and flickering flames."""
    def at(n):
        x, y = NODES[n][2]
        return x, y, NODES[n][1] < visible and -70 < x - cam < W + 70

    def px(x):
        return int(x - cam)
    for site in BOSS_SITES:
        sx_, sy_, ok_ = at(site)
        if ok_:
            draw_boss_site(s, site, px(sx_), sy_, t)
    # Training yard: dummies sway a little in a breeze
    x, y, ok = at(0)
    if ok:
        for dx in (-25, 25):
            sway = int(math.sin(t * 1.5 + dx) * 1.2)
            s.fill((225, 190, 95), (px(x + dx) - 1 + sway, int(y - 17), 2, 2))
    # Mossy Gate: butterflies
    x, y, ok = at(1)
    if ok:
        for i in range(2):
            a = t * (.8 + i * .3) + i * 3
            bx, by = x + math.cos(a) * (26 + i * 8), y - 20 + math.sin(a * 1.7) * 12
            flap = int(abs(math.sin(t * 14 + i)) * 3)
            col = (250, 210, 90) if i else (240, 140, 200)
            s.fill(col, (px(bx) - flap, int(by), flap + 1, 2)); s.fill(col, (px(bx) + 1, int(by), flap + 1, 2))
    # Wolf Run den: eyes blink, breath mist
    x, y, ok = at(2)
    if ok:
        if int(t * 1.3) % 5 == 0 and (t * 1.3) % 1 < .25:
            s.fill((28, 20, 30), (px(x - 25), int(y - 15), 2, 2)); s.fill((28, 20, 30), (px(x - 18), int(y - 15), 2, 2))
        k = (t * .5) % 1
        pygame.draw.circle(s, (210, 215, 225), (px(x - 14 + k * 8), int(y - 6 - k * 5)), max(1, int(3 - 2 * k)), 1)
    # Bog Hollow: a frog hopping from stone to stone
    x, y, ok = at(3)
    if ok:
        stones = [(x - 8, y - 14), (x + 4, y - 10), (x + 1, y - 2), (x + 10, y - 16), (x - 2, y - 11)]
        cyc = t * .9
        i0, k = int(cyc) % len(stones), cyc % 1
        a, b = stones[i0], stones[(i0 + 1) % len(stones)]
        fx = a[0] + (b[0] - a[0]) * min(1, k * 1.6)
        fy = a[1] + (b[1] - a[1]) * min(1, k * 1.6) - math.sin(min(1, k * 1.6) * math.pi) * 9
        fx, fy = px(fx), int(fy)
        pygame.draw.ellipse(s, (70, 170, 70), (fx - 3, fy - 2, 7, 4))
        s.fill((140, 220, 110), (fx - 2, fy - 2, 4, 1))
        s.fill((255, 255, 255), (fx - 3, fy - 3, 2, 2)); s.fill((255, 255, 255), (fx + 2, fy - 3, 2, 2))
        s.fill((20, 20, 20), (fx - 3, fy - 3, 1, 1)); s.fill((20, 20, 20), (fx + 3, fy - 3, 1, 1))
        for i in range(3):                       # bubbles and ripples in the murk
            q = (t * .6 + i / 3) % 1
            pygame.draw.circle(s, (140, 180, 110), (px(x - 30 + i * 22), int(y - 26 + i * 8)), int(1 + q * 4), 1)
    # Ogre Bridge: a fish leaps from the river
    x, y, ok = at(4)
    if ok:
        k = (t * .33) % 1
        if k < .35:
            u = k / .35
            fx, fy = px(x - 4 + u * 14), int(y + 18 - math.sin(u * math.pi) * 18)
            pygame.draw.ellipse(s, (210, 120, 70), (fx - 3, fy - 1, 7, 3))
            s.fill((255, 230, 190), (fx + 2, fy, 1, 1))
            if u > .85 or u < .1:
                pygame.draw.circle(s, (235, 250, 255), (fx, int(y + 18)), int(2 + u * 4) if u < .5 else 4, 1)
    # Thorn Throne: drifting pollen and petals
    x, y, ok = at(5)
    if ok:
        for i in range(8):
            q = (t * .12 + i / 8) % 1
            s.fill((255, 235, 140) if i % 2 else (240, 130, 170), (px(x - 40 + i * 11 + math.sin(t + i) * 6), int(y + 10 - q * 52), 2, 2))
    # Cinder Pass: a pebble now and then tumbles down the cliff
    x, y, ok = at(6)
    if ok:
        k = (t * .22) % 1
        if k < .3:
            u = k / .3
            s.fill((150, 100, 90), (px(x + 26 - u * 4), int(y - 30 + u * u * 42), 2, 2))
            if u > .9:
                pygame.draw.circle(s, (170, 140, 130), (px(x + 22), int(y + 12)), 4, 1)
    # Ash Chapel: windows flicker
    x, y, ok = at(7)
    if ok:
        for dx in (-33, -8):
            g = 170 + int(math.sin(t * 7 + dx) * 60)
            s.fill((255, g // 2 + 60, 40), (px(x + dx), int(y - 31), 3, 7))
    # Slag Run: molten drops fall from the ropes
    x, y, ok = at(8)
    if ok:
        for j, dx in enumerate((-24, -8, 10, 26)):
            q = (t * .7 + j * .27) % 1
            s.fill((255, 220, 110), (px(x + dx), int(y - 30 + q * 28), 2, 3))
            if q > .93:
                pygame.draw.circle(s, (255, 160, 60), (px(x + dx), int(y - 1)), 4, 1)
    # Lava Ford: bubbles pop beside the stones
    x, y, ok = at(9)
    if ok:
        for i in range(4):
            q = (t * .8 + i * .31) % 1
            bx, by = x - 22 + i * 15, y + (i % 2) * 8 - 4
            pygame.draw.circle(s, (255, 200, 90), (px(bx), int(by)), int(1 + q * 3), 1 if q < .85 else 0)
    # Smelter's Row: sparks leap from the furnaces
    x, y, ok = at(10)
    if ok:
        for j, dx in enumerate((-26, 0, 26)):
            for i in range(3):
                q = (t * 1.1 + j * .3 + i * .33) % 1
                s.fill((255, 210, 100), (px(x + dx + math.sin(q * 6 + j) * 5), int(y - 38 - q * 22), 1 + (q < .5), 1 + (q < .5)))
    # Obsidian Gate: the braziers burn
    x, y, ok = at(11)
    if ok:
        d = path_dir(11)
        n = pygame.Vector2(-d.y, d.x)
        side = 1 if d.x >= 0 else -1
        off = pygame.Vector2(n.x * 12 + side * 15, n.y * 7 + 2)
        for p in (pygame.Vector2(x, y) - off, pygame.Vector2(x, y) + off):
            fh = 5 + math.sin(t * 11 + p.x) * 2
            pygame.draw.polygon(s, (255, 120, 40), [(px(p.x) - 3, p.y - 3), (px(p.x), p.y - 3 - fh - 3), (px(p.x) + 3, p.y - 3)])
            pygame.draw.polygon(s, (255, 220, 100), [(px(p.x) - 1, p.y - 3), (px(p.x), p.y - 3 - fh), (px(p.x) + 1, p.y - 3)])
    # Tyrant's Forge: a hammer-strike every few seconds sprays sparks
    x, y, ok = at(12)
    if ok:
        k = (t * .45) % 1
        if k < .4:
            for i in range(8):
                a = i * .8 + 1
                r = k * 38 * (1 + i % 3 * .3)
                s.fill((255, 220, 100), (px(x + math.cos(a) * r), int(y - 2 + math.sin(a) * r * .5 - 8 * k + 20 * k * k), 2, 2))
        g = 150 + int(math.sin(t * 9) * 40)
        s.fill((255, g, 50), (px(x + 36), int(y - 8), 4, 3))
    # White Road: lanterns pulse
    x, y, ok = at(13)
    if ok:
        for dx, dy in ((-28, -4), (-10, -24), (22, -20), (34, 6)):
            r = 5 + int(math.sin(t * 3 + dx) * 1.5)
            s.blit(soft_circle(r + 3, (255, 218, 110), 60), (px(x + dx) - r - 3 + 1, int(y + dy) - 15 - r))
    # Glass Lake: glints and ripples
    x, y, ok = at(14)
    if ok:
        for i in range(5):
            q = (t * .5 + i * .21) % 1
            bx, by = x - 30 + (i * 17) % 60, y - 20 + (i * 11) % 28
            if q < .5:
                draw_twinkle(s, px(bx), int(by), 2 if q < .25 else 1, (255, 255, 255))
        k = (t * .4) % 1
        pygame.draw.ellipse(s, (230, 248, 255), (px(x + 12 - k * 14), int(y - 12 - k * 4), int(6 + k * 28), int(2 + k * 10)), 1)
    # Howling Peak: snow blows off the summit
    x, y, ok = at(15)
    if ok:
        for i in range(10):
            q = (t * .35 + i / 10) % 1
            s.fill((255, 255, 255), (px(x - 8 - q * 46), int(y - 60 + q * 12 + math.sin(q * 9 + i) * 3), 2, 1))
    # Icicle Hollow: drips fall from the arch
    x, y, ok = at(16)
    if ok:
        for i in range(3):
            q = (t * .6 + i * .33) % 1
            s.fill((210, 240, 255), (px(x - 10 + i * 10), int(y - 24 + q * 30), 1, 3))
            if q > .93:
                pygame.draw.circle(s, (235, 250, 255), (px(x - 10 + i * 10), int(y + 6)), 3, 1)
    # Rime Keep: a pennant ripples above the tower
    x, y, ok = at(17)
    if ok:
        pts = [(px(x + 31) + k * 2, y - 71 + math.sin(t * 6 - k * .7) * 1.5 + k * .2) for k in range(7)]
        pygame.draw.lines(s, (210, 70, 70), False, pts, 3)
        for dx in (-32, 28):                                   # the tower windows (same spots the keep draws them)
            g = 190 + int(math.sin(t * 5 + dx) * 40)
            s.fill((255, g, 110), (px(x + dx), int(y - 36), 4, 6))
    # Frozen Court: pillars glitter
    x, y, ok = at(18)
    if ok:
        for i in range(4):
            q = (t * .8 + i * .27) % 1
            if q < .4:
                side = -1 if i % 2 else 1
                draw_twinkle(s, px(x + side * (24 + (i // 2) * 11)), int(y - 30 + (i * 13) % 26), 2, (255, 255, 255))
    # Starlit Stair: the steps bob and shed stardust
    x, y, ok = at(19)
    if ok:
        for i in range(6):
            q = (t * .3 + i / 6) % 1
            s.fill((235, 225, 255), (px(x - 26 + i * 12 + math.sin(t + i) * 3), int(y + 14 - q * 36), 1, 1))
    # Sky Throne: a slow halo of light
    x, y, ok = at(20)
    if ok:
        for i in range(6):
            a = t * .7 + i * math.tau / 6
            draw_twinkle(s, px(x + math.cos(a) * 44), int(y - 30 + math.sin(a) * 16), 2, (255, 230, 150))
    # Ash Chapel bell idles with a faint sway when it is not being rung
    x, y, ok = at(7)
    if ok and not any(f[0] == "bell" for f in MAP_FX):
        sway = int(math.sin(t * 1.6) * 1.5)
        s.fill((28, 20, 30), (px(x - 16), int(y - 53), 8, 11))
        pygame.draw.polygon(s, (230, 185, 70), [(px(x - 14) + sway, y - 51), (px(x - 10) + sway, y - 51), (px(x - 9) + sway * 2, y - 44), (px(x - 15) + sway * 2, y - 44)])
        s.fill((120, 80, 30), (px(x - 13) + sway * 2, int(y - 43), 2, 2))


SKY_PLANETS = [  # x, y, radius, tone, ring, banded
    (1900, 152, 19, (150, 110, 200), True, True), (1665, 40, 8, (210, 130, 110), False, False), (1790, 24, 5, (120, 180, 210), False, False),
    (1640, 172, 6, (110, 190, 200), False, False), (1715, 20, 12, (120, 90, 170), False, True), (1962, 34, 15, (90, 140, 190), True, True),
    (2042, 176, 11, (214, 160, 96), False, True), (1762, 176, 8, (170, 90, 124), False, False),
    (2056, 44, 6, (230, 190, 120), False, False),
    (1982, 70, 3, (150, 200, 240), False, False)]


def deep_space(s, rect, seed):
    """Spiral galaxies, stars of many sizes and banded planets for the Ascended plane."""
    rng = random.Random(seed)
    for _ in range(9):                                             # distant spiral galaxies: tilted swirls of dots around a bright core
        cx, cy = rng.randrange(rect.x + 20, rect.right - 20), rng.randrange(12, rect.h - 12)
        if abs(cy - 112) < 20 and rng.random() < .5:
            continue
        size, tilt, tone = rng.randrange(6, 17), rng.uniform(0, math.pi), rng.choice([(190, 170, 255), (255, 200, 170), (160, 210, 255), (255, 170, 220)])
        for i in range(60):
            a, d = i * .42, 1 + i * size / 60
            for arm in (0, math.pi):
                gx, gy = math.cos(a + arm) * d, math.sin(a + arm) * d * .42
                x, y = cx + gx * math.cos(tilt) - gy * math.sin(tilt), cy + gx * math.sin(tilt) + gy * math.cos(tilt)
                k = 1 - i / 70
                s.fill(tuple(int(c * (.25 + .45 * k)) for c in tone), (int(x), int(y), 1, 1))
        pygame.draw.circle(s, (255, 245, 225), (cx, cy), 1)
        s.fill((255, 255, 255), (cx, cy, 1, 1))
    for _ in range(34):                                            # bright stars in several sizes
        x, y = rng.randrange(rect.x, rect.right), rng.randrange(rect.h)
        sz = rng.choice((1, 1, 2, 2, 3, 4))
        col = rng.choice([(255, 255, 255), (200, 220, 255), (255, 230, 190), (255, 200, 200)])
        s.blit(soft_circle(sz * 2 + 2, col, 24), (x - sz * 2 - 2, y - sz * 2 - 2))
        s.fill(col, (x - sz // 2, y - sz // 2, max(1, sz), max(1, sz)))
        if sz >= 3:
            pygame.draw.line(s, col, (x - sz * 2, y), (x + sz * 2, y))
            pygame.draw.line(s, col, (x, y - sz * 2), (x, y + sz * 2))
    for x, y, r, tone, ring, banded in SKY_PLANETS:
        if ring:
            pygame.draw.arc(s, (170, 140, 210), (x - r * 2, y - r // 2, r * 4, r), 0, math.pi, 2)
        pygame.draw.circle(s, shade(tone, -45), (x, y), r)
        pygame.draw.circle(s, tone, (x - r // 5, y - r // 5), r * 4 // 5)
        if banded:
            for b in range(-r + 3, r - 2, max(3, r // 3)):
                half = int(math.sqrt(max(0, r * r - b * b)))
                pygame.draw.line(s, shade(tone, -28 if (b // 3) % 2 else 18), (x - half + 2, y + b), (x + half - 2, y + b))
        pygame.draw.circle(s, shade(tone, 40), (x - r // 3, y - r // 3), max(1, r // 3))
        pygame.draw.circle(s, shade(tone, -70), (x, y), r, 1)                                       # one clean outline, centred on the planet
        if ring:
            pygame.draw.arc(s, (235, 210, 255), (x - r * 2, y - r // 2, r * 4, r), math.pi, math.tau, 2)
        if r >= 9 and not ring:                                                                   # a moon for the bigger ones
            pygame.draw.circle(s, (205, 200, 215), (x + r + 7, y - r // 2), max(2, r // 5))


def galaxy(s, rect, seed, planets):
    """Starfield, nebula swirls and planets, used by the Ascension map and battle backdrop."""
    rng = random.Random(seed)
    for y in range(rect.y, rect.bottom, 4):
        k = (y - rect.y) / rect.h
        s.fill((int(10 + 22 * k), int(5 + 8 * k), int(30 + 34 * k)), (rect.x, y, rect.w, 4))
    cloud = pygame.Surface(rect.size, pygame.SRCALPHA)
    for arm in range(max(3, rect.w // 90)):
        cx, cy = rng.randrange(rect.w), rng.randrange(rect.h * 2 // 3)
        tone = rng.choice([(150, 60, 190), (60, 90, 200), (200, 70, 130), (50, 150, 170)])
        for i in range(46):
            a, d = i * .27 + arm * 2, 3 + i * 1.5
            r = rng.randrange(5, 15)
            for turn in (0, math.pi):
                puff = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
                pygame.draw.circle(puff, (*tone, max(8, 34 - i // 2)), (r, r), r)
                cloud.blit(puff, (cx + math.cos(a + turn) * d - r, cy + math.sin(a + turn) * d * .5 - r))
    s.blit(cloud, rect.topleft)
    for _ in range(rect.w * rect.h // 260):
        g = rng.randrange(110, 256)
        s.fill((g, g - rng.randrange(0, 40), 255), (rect.x + rng.randrange(rect.w), rect.y + rng.randrange(rect.h), 1, 1))
    for (x, y, r, tone, ring) in planets:
        if ring:
            pygame.draw.arc(s, (170, 140, 210), (x - r * 2, y - r // 2, r * 4, r), 0, math.pi, 2)
        pygame.draw.circle(s, shade(tone, -40), (x, y), r)
        pygame.draw.circle(s, tone, (x - r // 5, y - r // 5), r * 4 // 5)
        pygame.draw.circle(s, shade(tone, 40), (x - r // 3, y - r // 3), max(1, r // 3))
        if ring:
            pygame.draw.arc(s, (235, 210, 255), (x - r * 2, y - r // 2, r * 4, r), math.pi, math.tau, 2)


def platform(s, x, y, w):
    """A slab of rock floating in the void."""
    poly(s, (66, 46, 104), [(x - w, y), (x + w, y), (x + w // 2, y + w // 3 + 3), (x, y + w // 2 + 5), (x - w // 2, y + w // 3)])
    pygame.draw.ellipse(s, (146, 116, 196), (x - w, y - w // 5 - 1, w * 2, w * 2 // 5 + 3))
    pygame.draw.ellipse(s, (184, 156, 224), (x - w + 3, y - w // 5, w * 2 - 6, max(2, w * 2 // 5 - 2)))


def map_overlay():
    """Bridges, landmarks and floating platforms: drawn over the roads, under the markers."""
    if "overlay" not in _cache:
        s = pygame.Surface((MAP_W, VIEW.h), pygame.SRCALPHA)
        rivers = river_points()
        for n in range(1, len(NODES)):
            run = []
            for q in road_points(n) + [pygame.Vector2(-99, -99)]:
                wet = any(q.distance_squared_to(w) < 100 for reg, pts in rivers if reg != 1 for w in pts)
                if wet and not any(q.distance_to(NODES[k][2]) < 40 for k in (4, 14)):
                    run.append(q)
                    continue
                if len(run) > 2:                   # planks and rails wherever a road crosses water
                    a, b = run[0], run[-1]
                    along = (b - a).normalize()
                    a, b = a - along * 4, b + along * 4
                    side = pygame.Vector2(-along.y, along.x) * 7
                    poly(s, (156, 110, 66), [a + side, b + side, b - side, a - side])
                    for i in range(1, int(a.distance_to(b) // 4) + 1):
                        c = a + along * i * 4
                        pygame.draw.line(s, (104, 70, 44), c + side * .8, c - side * .8)
                    for rail in (side, -side):
                        pygame.draw.line(s, (86, 56, 38), a + rail, b + rail, 2)
                        for c in (a, b):
                            box(s, (190, 150, 95), int(c.x + rail.x) - 1, int(c.y + rail.y) - 4, 3, 5)
                run = []
        for n in range(1, len(NODES)):                   # where a road meets the lava, the road itself becomes basalt stepping stones
            pts, mask = road_points(n), lava_mask(n)
            idx = [i for i, wet in enumerate(mask) if wet]
            if idx:
                lo, hi = max(0, idx[0] - 4), min(len(pts) - 1, idx[-1] + 4)
                for k, i in enumerate(range(lo, hi + 1, 5)):
                    p = pts[i]
                    r = 5 + (k * 5) % 3
                    ox, oy = p.x + ((k * 7) % 5 - 2), p.y + ((k * 3) % 4 - 1)
                    pygame.draw.ellipse(s, (40, 18, 18), (ox - r - 1, oy - r // 2 - 1, r * 2 + 2, r + 4))
                    pygame.draw.ellipse(s, (255, 120, 40), (ox - r - 2, oy + 1, r * 2 + 4, 3))       # lava lapping at the base
                    pygame.draw.ellipse(s, (98, 78, 80), (ox - r, oy - r // 2, r * 2, r + 1))
                    pygame.draw.ellipse(s, (146, 120, 112), (ox - r + 2, oy - r // 2 + 1, r + 1, max(2, r // 2)))
        for n in range(FIRST_SKY, len(NODES)):          # past Frostveil the path is floating stones
            for q in road_points(n)[::8]:
                if q.x > BORDERS[2][0] + 14 and all(q.distance_to(NODES[k][2]) > 40 for k in range(FIRST_SKY, len(NODES))):
                    platform(s, int(q.x), int(q.y) + 4, 10)
        for n, node in enumerate(NODES):
            if n in BOSS_SITES:                      # the three shard bosses' sites are alive: drawn every frame instead
                continue
            draw_landmark(s, n, *node[2], path_dir(n))
            landmark_extras(s, n, *node[2])
        _cache["overlay"] = s
    return _cache["overlay"]


def draw_border(s, i, x):
    """A wall, ridge or star fence between two regions, with a gate where the road passes and a signpost."""
    gate = BORDERS[i][1]
    rng = random.Random(i + 70)
    for y in range(-4, VIEW.h + 8, 7):
        if abs(y - gate) < 17:
            continue
        wx = x + int(math.sin(y / 17) * 3)
        if i == 0:                                 # rocky ridge
            w = rng.randrange(7, 12)
            poly(s, (104, 78, 66), [(wx - w, y + 5), (wx - 2, y - 7), (wx + 3, y - 3), (wx + w, y + 5)])
            pygame.draw.line(s, (168, 134, 108), (wx - w + 2, y + 3), (wx - 2, y - 5))
        elif i == 1:                               # stone wall, ash on one face and snow on top
            box(s, (126, 128, 150), wx - 5, y, 10, 6)
            s.fill((235, 244, 255), (wx - 5, y, 10, 2))
        else:                                      # fence of light
            box(s, (190, 165, 235), wx - 2, y, 3, 7)
            pygame.draw.circle(s, (240, 225, 255), (wx - 1, y), 2)
    for edge in (gate - 19, gate + 19):            # gate posts
        top = edge - (14 if edge < gate else 6)
        box(s, [(128, 86, 52), (104, 104, 128), (206, 180, 245)][i], x - 5, top, 10, 20)
        poly(s, [(190, 70, 60), (235, 244, 255), (255, 220, 110)][i], [(x - 7, top), (x, top - 8), (x + 7, top)])
    font = _cache.get("sign_font") or _cache.setdefault("sign_font", pygame.font.Font(None, 14))
    text = font.render(REGIONS[i + 1][0].upper(), False, (255, 232, 170))
    w = text.get_width() + 10
    left = x - w // 2
    box(s, (128, 86, 52), x - 1, 36, 3, 16)
    box(s, (86, 56, 40), left, 24, w, 13, (230, 190, 110))
    s.blit(text, (left + 5, 27))


def world_map(visible):
    """visible: number of regions revealed; the others are grey and unexplored."""
    key = ("map", visible)
    if key not in _cache:
        if "map_full" not in _cache:
            _cache["map_full"] = paint_map()
        s = _cache["map_full"].copy()
        for reg in range(visible, 4):
            x0, x1 = REGION_X[reg], REGION_X[reg + 1] if reg < 3 else MAP_W
            rng = random.Random(reg + 40)
            s.fill((78, 78, 90), (x0, 0, x1 - x0, VIEW.h))
            for _ in range(420):
                g = rng.choice((68, 73, 84, 90))
                pygame.draw.ellipse(s, (g, g, g + 12), (rng.randrange(x0, x1 - 30), rng.randrange(-5, VIEW.h), rng.randrange(14, 30), rng.randrange(6, 13)))
            cx = x0 + (150 if reg == 1 else 210)
            pygame.draw.arc(s, (190, 190, 200), (cx - 13, 62, 26, 36), 0, math.pi, 4)
            pygame.draw.rect(s, (190, 190, 200), (cx - 20, 79, 40, 30), border_radius=4)
            pygame.draw.rect(s, (60, 60, 70), (cx - 3, 87, 6, 13))
        _cache[key] = s
    return _cache[key]


def draw_borders(s, cam, visible):
    for i in range(min(3, visible - 1)):       # a border appears only once the land beyond it is known
        key = ("border", i)
        if key not in _cache:
            surf = pygame.Surface((180, VIEW.h), pygame.SRCALPHA)
            draw_border(surf, i, 90)
            _cache[key] = surf
        s.blit(_cache[key], (BORDERS[i][0] - 90 - cam, 0))


CRITTERS = [(0, 150, 178, 34, (236, 230, 214), "rabbit"), (0, 395, 62, 24, (165, 105, 62), "rabbit"),
            (1, 598, 176, 28, (60, 32, 34), "rabbit"), (1, 830, 62, 30, (60, 32, 34), "rabbit"),
            (2, 1110, 64, 34, (246, 250, 255), "wolf"), (2, 1255, 178, 30, (236, 242, 250), "wolf"),
            (2, 1385, 70, 32, (228, 236, 246), "wolf"), (2, 1500, 172, 28, (246, 250, 255), "wolf")]
CRITTER_OFF = {}      # clicked critters: index -> {mode, t0, gone, ...}; they come back after a while
MAP_FX = []           # short-lived map effects: [kind, world x, world y, start time, ...]


def critter_range(i):
    """The dry stretch (low, high offset from its home) a critter may roam without wading into a river or lake."""
    key = ("crit", i)
    if key not in _cache:
        _, x, y, roam, _, _ = CRITTERS[i]
        start = next((d for d in sorted(range(-60, 61, 3), key=abs) if not is_wet(x + d, y)), 0)
        lo = hi = start
        while lo - 3 >= -roam and not is_wet(x + lo - 3, y):
            lo -= 3
        while hi + 3 <= roam and not is_wet(x + hi + 3, y):
            hi += 3
        _cache[key] = (lo, hi)
    return _cache[key]


def critter_pos(i, t):
    _, x, y, roam, _, _ = CRITTERS[i]
    lo, hi = critter_range(i)
    phase = t * .45 + i * 1.7
    face = 1 if math.cos(phase) > 0 else -1
    hop = abs(math.sin(t * 7 + i)) * (3 if abs(math.cos(phase)) > .25 else 0)
    return x + (lo + hi) / 2 + math.sin(phase) * (hi - lo) / 2, y - hop, face


def bird_pos(i, t):
    return (t * (17 + i * 2) + i * 131) % (REGION_X[1] - 20), 22 + i * 11 + math.sin(t * 1.4 + i) * 7


def draw_rabbit(s, sx, sy, face, tone, reg):
    pygame.draw.ellipse(s, (25, 20, 28), (sx - 6, sy - 5, 12, 8))
    pygame.draw.ellipse(s, tone, (sx - 5, sy - 4, 10, 6))
    pygame.draw.circle(s, tone, (sx + 5 * face, sy - 5), 3)
    if reg == 1:                       # long ears swept back from the head, whichever way it faces
        hx = sx + 5 * face
        pygame.draw.line(s, tone, (hx - face, sy - 7), (hx - face * 4, sy - 13), 2)
        pygame.draw.line(s, tone, (hx, sy - 7), (hx - face * 2, sy - 14), 2)
        pygame.draw.circle(s, (230, 190, 170), (sx - 6 * face, sy - 3), 2)      # cotton tail
    else:
        pygame.draw.line(s, tone, (sx + 5 * face, sy - 7), (sx + 4 * face, sy - 11), 2)
    s.fill((20, 16, 24), (sx + 6 * face, sy - 6, 1, 1))


def draw_wolf(s, sx, sy, face, tone, howl=False):
    """A white Frostveil wolf, about a rabbit's size; howl lifts its head to the sky."""
    grey = (186, 198, 216)
    pygame.draw.ellipse(s, (25, 20, 28), (sx - 8, sy - 5, 16, 8))
    pygame.draw.ellipse(s, tone, (sx - 7, sy - 4, 14, 6))
    for lx in (-5, -2, 3, 6):
        pygame.draw.line(s, grey, (sx + lx, sy + 1), (sx + lx, sy + 3))
    pygame.draw.line(s, tone, (sx - 6 * face, sy - 3), (sx - 10 * face, sy - 7 + 3 * howl), 2)
    hx, hy = sx + 6 * face, sy - 5 - 4 * howl
    if howl:
        pygame.draw.line(s, tone, (sx + 4 * face, sy - 4), (hx, hy), 3)
    pygame.draw.circle(s, tone, (hx, hy), 3)
    if howl:
        pygame.draw.line(s, tone, (hx, hy - 1), (hx + 2 * face, hy - 6), 3)
        s.set_at((hx + 2 * face, hy - 7), (90, 90, 110))
    else:
        pygame.draw.polygon(s, grey, [(hx + 2 * face, hy - 1), (hx + 6 * face, hy + 1), (hx + 2 * face, hy + 2)])
        s.set_at((hx + 6 * face, hy + 1), (50, 50, 64))
    pygame.draw.polygon(s, tone, [(hx - face, hy - 2), (hx, hy - 6), (hx + 2 * face, hy - 2)])
    pygame.draw.line(s, grey, (hx, hy - 5), (hx, hy - 3))
    s.fill((20, 16, 24), (hx + face, hy - 1, 1, 1))


def map_life(s, cam, t, visible):
    """Small movements: water glints, lava, smoke, birds, critters, snow and stars."""
    def on(x):
        return -20 < x - cam < W + 20
    for k, (reg, pts) in enumerate(river_points()):
        if reg >= visible:
            continue
        for j in range(5):
            q = pts[int(t * (9 if reg == 1 else 22) + j * len(pts) / 5 + k * 7) % len(pts)]
            if on(q.x):
                if reg == 1:
                    r = 1 + int((math.sin(t * 5 + j * 2) + 1) * 1.5)
                    pygame.draw.circle(s, (255, 225, 100), (int(q.x) - cam + j % 3 - 1, int(q.y)), r)
                else:
                    s.fill((235, 250, 255), (int(q.x) - cam - 3 + j % 4, int(q.y), 4, 1))
    for j, (x, y) in enumerate(SMOKE):
        if NODES[0][1] <= sum(x >= b for b in REGION_X[1:4]) < visible and on(x):
            for i in range(5):
                k = (t * .35 + i / 5 + j * .3) % 1
                g = int(215 - 70 * k)
                pygame.draw.circle(s, (g, g, g + 6), (int(x - cam + math.sin(k * 5 + j) * 4 + k * 9), int(y - 3 - k * 26)),
                                   max(1, int(2 + 3 * k - 4 * max(0, k - .7))))
    for i in range(5):                             # birds over the March
        x = (t * (17 + i * 2) + i * 131) % (REGION_X[1] - 20)
        y = 22 + i * 11 + math.sin(t * 1.4 + i) * 7
        if on(x):
            flap = math.sin(t * 9 + i * 2) * 3
            pygame.draw.lines(s, (30, 30, 45), False, [(x - cam - 5, y - flap), (x - cam, y), (x - cam + 5, y - flap)], 1)
    map_ambient(s, cam, t, visible)
    for i, (reg, x, y, roam, tone, kind) in enumerate(CRITTERS):
        if reg >= visible:
            continue
        off, howl = CRITTER_OFF.get(i), False
        if off:
            age = t - off["t0"]
            if age > off["gone"]:
                del CRITTER_OFF[i]
                off = None
            elif off["mode"] == "howl" and age < 1.5:
                px, py, face, howl = off["x"], off["y"], off["face"], True
            elif off["mode"] == "hide" and age < 1.4:         # startled: a quick spin, then bounding away
                face = off["face"]
                px = off["x"] + face * max(0, age - .25) * 70
                py = off["y"] - (abs(math.sin(age * 9)) * 9 if age > .25 else math.sin(age * 12) ** 2 * 5)
                if age < .25:
                    face = 1 if int(age * 40) % 2 else -1
                if on(px):
                    draw_rabbit(s, int(px) - cam, int(py), face, tone, reg)
                    if age < .5:
                        draw_twinkle(s, int(px) - cam, int(py) - 14, 3, (255, 240, 170))
                continue
            else:
                continue
        if not off:
            px, py, face = critter_pos(i, t)
        if on(px):
            if kind == "wolf":
                draw_wolf(s, int(px) - cam, int(py), face, tone, howl)
            else:
                draw_rabbit(s, int(px) - cam, int(py), face, tone, reg)
    for i in range(16):                            # embers in the wastes
        x = REGION_X[1] + 14 + (i * 97) % 400
        if visible > 1 and on(x):
            k = (t * .3 + i * .23) % 1
            s.fill((255, 130 + int(100 * k), 50), (int(x - cam + math.sin(t + i) * 5), int(190 - k * 170 - i % 5 * 4), 2, 2))
    if visible > 2:                                # snowfall
        for i in range(70):
            x = REGION_X[2] + 12 + (i * 67 + t * (5 + i % 5)) % 425
            if on(x):
                y = (i * 41 + t * (13 + i % 11)) % VIEW.h
                s.fill((255, 255, 255), (int(x - cam + math.sin(t * 2 + i) * 3), int(y), 1 + i % 2, 1 + i % 2))
    if visible > 3:                                # twinkling and drifting stars
        for i in range(90):
            x = REGION_X[3] + 10 + (i * 83 + t * (3 + i % 4)) % (MAP_W - REGION_X[3] - 20)
            y = (i * 47) % VIEW.h
            if on(x):
                k = math.sin(t * (2 + i % 5) + i)
                if k > .75:
                    draw_twinkle(s, int(x) - cam, y, 3 if k > .92 else 2, (220, 200, 255))
                elif k > -.2:
                    s.fill((235, 225, 255), (int(x) - cam, y, 1, 1))
        k = (t * .23) % 1.6
        if k < .5:                                 # a shooting star now and then
            x, y = 1590 - k * 300 - cam, 8 + k * 110
            pygame.draw.line(s, (255, 245, 220), (x, y), (x + 18, y - 7))


def paint_map():
    rng = random.Random(9)
    s = pygame.Surface((MAP_W, VIEW.h))
    bounds = REGION_X
    for reg, region in enumerate(REGIONS):
        x0, x1, ground = bounds[reg], bounds[reg + 1], region[3] if reg < 3 else region[1]
        s.fill(ground, (x0, 0, x1 - x0, VIEW.h))
        for _ in range((x1 - x0)):                # soft painted patches, feathered across borders
            x, y = rng.randrange(x0 - 14, x1), rng.randrange(-4, VIEW.h)
            pygame.draw.ellipse(s, shade(ground, rng.choice((-10, -5, 6, 11))), (x, y, rng.randrange(10, 30), rng.randrange(5, 13)))
    rivers = river_points()
    tones = {0: (70, 140, 200), 1: (225, 90, 30), 2: (130, 185, 225)}
    glows = {0: (140, 200, 235), 1: (255, 190, 70), 2: (215, 240, 255)}
    for width, part in ((19, 0), (15, 1), (11, 2), (3, 3)):       # all banks first, so joins stay clean
        for k, (reg, pts) in enumerate(rivers):
            c = tones[reg]
            c = (shade(c, -15), shade(c, -45), c, glows[reg])[part]
            thin = 5 if k == 1 else 0
            for q in pts:
                if width - thin > 0:
                    pygame.draw.circle(s, c, q, max(1, (width - thin) // 2))
    for reg, pts in rivers:
        for q in pts[::6]:
            s.fill((255, 255, 255), (int(q.x) + rng.randrange(-4, 3), int(q.y), 3, 1))
    sky = pygame.Rect(REGION_X[3], 0, MAP_W - REGION_X[3], VIEW.h)            # one seamless sky, so nothing is cut off behind the Black Hole
    s.fill(REGIONS[3][1], (BASE_W, 0, MAP_W - BASE_W, VIEW.h))
    galaxy(s, sky, 77, [])
    deep_space(s, sky, 91)
    roads = [q for n in range(1, len(NODES)) for q in road_points(n)]
    water = [q for _, pts in rivers for q in pts]
    keep = [pygame.Rect(n[2][0] - 50, n[2][1] - 52, 100, 80) for n in NODES]     # clearings around every location
    def clear(x, y, pad):
        return (not any(r.inflate(pad * 2, pad * 2).collidepoint(x, y) for r in keep)
                and not any(abs(x - q.x) < 10 + pad and abs(y - 5 - q.y) < 10 + pad for q in roads)
                and not any(abs(x - q.x) < 11 + pad and abs(y - 7 - q.y) < 11 + pad for q in water)
                and not any(abs(x - b[0]) < 17 for b in BORDERS))
    for x, y in [(rng.randrange(BASE_W), rng.randrange(8, 196)) for _ in range(1300 * BASE_W // 1600)]:     # ground detail
        reg = sum(x >= b for b in bounds[1:4])
        if reg == 3 or not clear(x, y, 0):
            continue
        if reg == 0:
            c = rng.choice([(110, 170, 85), (240, 225, 110), (235, 140, 165), (100, 160, 80)])
            s.fill(c, (x, y, 2, 2))
            s.fill((45, 100, 55), (x, y + 2, 1, 2))
        elif reg == 1:
            pygame.draw.lines(s, (95, 55, 45), False, [(x, y), (x + 4, y + 2), (x + 7, y)])
        else:
            s.fill((245, 250, 255), (x, y, 2, 1))
    craters = []
    for _ in range(300):                          # craters of many sizes in the wastes
        x, y, r = rng.randrange(bounds[1] + 14, bounds[2] - 14), rng.randrange(24, 188), rng.choice((5, 6, 8, 11, 15))
        if len(craters) < 22 and clear(x, y, r - 3) and all(math.hypot(x - a, y - b) > r + c + 6 for a, b, c in craters):
            craters.append((x, y, r))
            pygame.draw.ellipse(s, (185, 120, 80), (x - r, y - r // 2 - 1, r * 2, r + 3))
            pygame.draw.ellipse(s, (82, 45, 40), (x - r + 2, y - r // 2 + 1, r * 2 - 4, r - 1))
            pygame.draw.ellipse(s, (58, 30, 32), (x - r + 4, y - r // 2 + 1, max(2, r * 2 - 8), max(2, r // 2)))
            if r >= 11:
                pygame.draw.ellipse(s, (245, 125, 40), (x - r // 2, y - 1, r, r // 3))
    for x, y in sorted(((rng.randrange(BASE_W), rng.randrange(22, 190)) for _ in range(2100 * BASE_W // 1600)), key=lambda q: q[1]):
        reg = sum(x >= b for b in bounds[1:4])
        if reg == 3 or not clear(x, y, 4) or any(math.hypot(x - a, y - b) < c + 9 for a, b, c in craters):
            continue
        if math.sin(x / 31) + math.sin(y / 19 + x / 57) < 0.25:   # leave clearings between clusters
            continue
        k, h = rng.randrange(8), rng.randrange(10, 18)
        if reg < 3:
            pygame.draw.ellipse(s, shade(REGIONS[reg][3], -35), (x - 8, y - 2, 17, 6))
        if reg == 0:
            if k < 3:
                pine(s, x, y, h, rng.choice([(35, 92, 58), (45, 108, 60), (28, 76, 55)]))
            elif k < 6:                            # round oak, sometimes in blossom or autumn
                leaf = rng.choice([(60, 130, 55), (85, 150, 60), (50, 115, 60), (200, 120, 60), (215, 135, 165)]
                                  if k == 5 else [(60, 130, 55), (85, 150, 60)])
                s.fill((90, 62, 42), (x - 1, y - 5, 3, 7))
                for dx, dy, r in ((-4, -7, 4), (4, -7, 4), (0, -11, 5)):
                    pygame.draw.circle(s, leaf, (x + dx, y + dy), r)
                    pygame.draw.circle(s, shade(leaf, 35), (x + dx - 1, y + dy - 2), 1)
            elif k == 6:                           # birch
                s.fill((225, 225, 210), (x - 1, y - 11, 2, 13))
                s.fill((60, 55, 55), (x - 1, y - 7, 1, 1))
                pygame.draw.ellipse(s, (130, 180, 75), (x - 5, y - 18, 11, 10))
            else:                                  # bush with berries
                pygame.draw.ellipse(s, (48, 112, 55), (x - 7, y - 5, 14, 8))
                for dx in (-3, 2):
                    s.fill((220, 60, 70), (x + dx, y - 3, 2, 2))
        elif reg == 1:
            if k < 4:                              # jagged rocks
                w = rng.randrange(5, 11)
                pygame.draw.polygon(s, (88, 52, 52), [(x - w, y), (x - 2, y - h + 2), (x + 1, y - h // 2), (x + 4, y - h + 5), (x + w, y)])
                pygame.draw.line(s, (165, 100, 75), (x - w + 1, y - 1), (x - 2, y - h + 3))
            elif k < 6:                            # burnt tree
                for a, b in (((x, y), (x, y - h)), ((x, y - h // 2), (x - 5, y - h + 1)), ((x, y - h // 3), (x + 5, y - h + 4))):
                    pygame.draw.line(s, (50, 32, 32), a, b, 2)
            elif k == 6:                           # bones
                pygame.draw.arc(s, (225, 210, 185), (x - 6, y - 7, 12, 12), 0, math.pi, 1)
                pygame.draw.circle(s, (225, 210, 185), (x + 7, y - 1), 2)
            else:
                pygame.draw.circle(s, (255, 160, 50), (x, y), 2)
        elif reg == 2:
            if k < 3:                              # snowy peaks
                w = rng.randrange(7, 13)
                pygame.draw.polygon(s, (112, 138, 182), [(x - w, y), (x, y - h), (x + w, y)])
                pygame.draw.polygon(s, (245, 250, 255), [(x - w // 3 - 1, y - h * 2 // 3), (x, y - h), (x + w // 3 + 1, y - h * 2 // 3)])
            elif k < 6:                            # snow-capped pine
                pine(s, x, y, h, (70, 105, 125))
                pygame.draw.polygon(s, (240, 248, 255), [(x - 3, y - h + 5), (x, y - h), (x + 3, y - h + 5)])
            elif k == 6:                           # ice crystals
                for dx, hh in ((-4, 7), (0, 12), (4, 8)):
                    pygame.draw.polygon(s, (150, 215, 250), [(x + dx - 2, y), (x + dx, y - hh), (x + dx + 2, y)])
            else:                                  # frozen pond
                pygame.draw.ellipse(s, (150, 195, 230), (x - 8, y - 5, 17, 8))
                pygame.draw.line(s, (230, 245, 255), (x - 4, y - 2), (x + 2, y - 3))
    return s


def draw_shard(s, x, y, i, owned, size=8):
    pts = [(x, y - size), (x + size * 0.6, y), (x, y + size), (x - size * 0.6, y)]
    pygame.draw.polygon(s, SHARD_COLORS[i] if owned else (55, 48, 70), pts)
    pygame.draw.polygon(s, (255, 235, 150) if owned else (110, 100, 130), pts, 1)


def draw_power(s, x, y, i, live):
    """A tiny symbol for each shard power: green beam, flame, crystal."""
    d = pygame.draw
    c = (lambda a: a) if live else (lambda a: (70, 66, 82))
    if i == 0:
        d.line(s, c((40, 150, 70)), (x - 8, y + 7), (x + 5, y - 6), 5)
        d.line(s, c((150, 255, 150)), (x - 8, y + 7), (x + 5, y - 6), 2)
        d.polygon(s, c((220, 255, 200)), [(x + 9, y - 10), (x + 1, y - 7), (x + 6, y - 2)])
    elif i == 1:
        d.polygon(s, c((235, 90, 30)), [(x, y - 11), (x + 7, y), (x + 5, y + 8), (x - 5, y + 8), (x - 7, y), (x - 2, y - 4)])
        d.polygon(s, c((255, 210, 80)), [(x, y - 3), (x + 4, y + 3), (x + 2, y + 8), (x - 2, y + 8), (x - 4, y + 3)])
    else:
        pts = [(x, y - 10), (x + 7, y - 2), (x + 4, y + 9), (x - 4, y + 9), (x - 7, y - 2)]
        d.polygon(s, c((110, 190, 255)), pts)
        d.polygon(s, c((220, 245, 255)), [(x, y - 10), (x + 2, y - 2), (x, y + 9), (x - 2, y - 2)])
        d.polygon(s, c((230, 250, 255)), pts, 1)


# ===================== UI TOOLKIT =====================
class UI:
    def __init__(self, screen):
        self.s = screen
        self.fonts, self.texts, self.hover = {}, {}, {}
        self.mouse, self.click, self.down, self.tip = (0, 0), False, False, None
        self.fixed_tip = False      # enemy info sits in the bottom-right corner instead of following the mouse
        self.wheel = 0          # scroll-wheel notches this frame
        self.block = None      # rect of a floating panel that swallows input underneath

    def over(self, rect):
        r = pygame.Rect(rect)
        return r.collidepoint(self.mouse) and not (self.block and self.block.collidepoint(self.mouse))

    def font(self, size):
        if size not in self.fonts:
            self.fonts[size] = pygame.font.Font(None, size)
        return self.fonts[size]

    def text(self, msg, pos, color=(235, 232, 220), size=16, anchor="topleft", fit=None):
        while fit and size > 11 and self.font(size).size(msg)[0] > fit:
            size -= 1
        key = (msg, color, size)
        if key not in self.texts:
            if len(self.texts) > 700:
                self.texts.clear()
            fg = self.font(size).render(msg, True, color)
            sh = self.font(size).render(msg, True, (12, 10, 20))
            s = pygame.Surface((fg.get_width() + 1, fg.get_height() + 1), pygame.SRCALPHA)
            s.blit(sh, (1, 1))
            s.blit(fg, (0, 0))
            self.texts[key] = s
        s = self.texts[key]
        self.s.blit(s, s.get_rect(**{anchor: (int(pos[0]), int(pos[1]))}))

    def panel(self, rect, fill=(38, 32, 56), edge=(190, 150, 80)):
        r = pygame.Rect(rect)
        pygame.draw.rect(self.s, (10, 8, 16), r.move(2, 2), border_radius=3)
        pygame.draw.rect(self.s, fill, r, border_radius=3)
        pygame.draw.line(self.s, shade(fill, 30), (r.x + 3, r.y + 3), (r.right - 4, r.y + 3))
        pygame.draw.rect(self.s, edge, r, 1, border_radius=3)
        pygame.draw.rect(self.s, (80, 62, 50), r.inflate(-4, -4), 1, border_radius=2)
        for c in (r.topleft, (r.right - 3, r.y), (r.x, r.bottom - 3), (r.right - 3, r.bottom - 3)):
            pygame.draw.rect(self.s, (255, 220, 120), (*c, 3, 3))

    def button(self, rect, label, enabled=True, active=False, size=16):
        r = pygame.Rect(rect)
        over = enabled and self.over(r)
        k = tuple(r)
        h = self.hover[k] = self.hover.get(k, 0) * 0.75 + (0.25 if over or active else 0)
        press = 1 if over and self.down else 0
        fill = (int(70 + 60 * h), int(52 + 35 * h), int(90 + 20 * h)) if enabled else (50, 48, 56)
        self.panel(r.move(press, press), fill, (255, 220, 120) if over or active else (150, 120, 80))
        self.text(label, (r.centerx + press, r.centery + press),
                  (240, 235, 220) if enabled else (125, 120, 125), size, "center", r.w - 6)
        if over and self.click:
            self.click = False
            return True
        return False

    def bar(self, rect, frac, color):
        r = pygame.Rect(rect)
        pygame.draw.rect(self.s, (15, 12, 22), r.inflate(2, 2))
        pygame.draw.rect(self.s, (60, 45, 55), r)
        w = int(r.w * max(0, min(1, frac)))
        if w:
            pygame.draw.rect(self.s, color, (r.x, r.y, w, r.h))
            pygame.draw.line(self.s, shade(color, 80), (r.x, r.y), (r.x + w - 1, r.y))

    def slot(self, rect, item, fav, t, selected=False, empty=""):
        r = pygame.Rect(rect)
        over = self.over(r)
        col = RARITIES[item["rarity"]][1] if item else (80, 72, 100)
        if item and item["rarity"] >= 2:
            g = int(2 + math.sin(t * 5) * 1.5)
            pygame.draw.rect(self.s, tuple(c // 2 for c in col), r.inflate(g * 2, g * 2), 1, border_radius=4)
        pygame.draw.rect(self.s, (65, 54, 90) if over or selected else (24, 20, 38), r)
        pygame.draw.rect(self.s, (255, 255, 255) if selected else col, r, 2 if over or selected else 1)
        if item:
            icon = item_icon(item, fav)
            self.s.blit(icon, icon.get_rect(center=r.center))
        elif empty:
            self.text(empty, r.center, (100, 92, 125), 14, "center")
        return over

    def wrap(self, line, width, size=16):
        out = [""]
        for word in line.split():
            joined = f"{out[-1]} {word}".strip()
            if out[-1] and self.font(size).size(joined)[0] > width:
                out.append(word)
            else:
                out[-1] = joined
        return out

    def draw_tip(self):
        if not self.tip:
            return
        lines = [part for line in self.tip for part in self.wrap(line, 290)]
        w = max(self.font(16).size(t)[0] for t in lines) + 14
        h = len(lines) * 12 + 10
        x = max(2, min(self.mouse[0] + 10, W - w - 4))
        y = self.mouse[1] + 12 if self.mouse[1] + 12 + h < H else max(2, self.mouse[1] - h - 4)
        if self.fixed_tip:
            x, y = W - w - 12, H - h - 12
        self.panel((x, y, w, h), (22, 18, 34))
        for i, line in enumerate(lines):
            self.text(line, (x + 7, y + 6 + i * 12))


# ===================== ITEMS, SAVING AND HERO =====================
def drop_weights(level):
    return [w for lvl, w in DROP_TABLE if level >= lvl][-1]


def stat_value(stat, level, power, share):
    grow = 1 + (0.09 if stat in SLOW_STATS else 0.22) * (level - 1)
    return max(1, round(STAT_BASE[stat] * share * power * grow * random.uniform(0.85, 1.15)))


def make_item(level, slot=None, rarity=None, luck=0.0, slots=None):
    if rarity is None:
        weights = drop_weights(level)
        rarity = random.choices(range(len(weights)), weights)[0]
        if rarity + 1 < len(weights) and random.random() < luck * 0.3:
            rarity += 1
    slot = slot or random.choice(slots or SLOTS)
    name, colour, power, second, third, pct_chance, pct_size, _ = RARITIES[rarity]
    lines = []                                     # (stat, share of a full roll)
    if slot in GEAR_AFFINITY:
        a, b, c = GEAR_AFFINITY[slot]
        lines.append((a, 1.0))
        if random.random() < second:
            lines.append((b, 0.45))
            if random.random() < third:
                lines.append((c, 0.3))
    elif slot == "relic":
        picks = random.sample(WILD, 3)
        lines.append((picks[0], 0.9))
        if random.random() < second:
            lines.append((picks[1], 0.5))
            if random.random() < third:
                lines.append((picks[2], 0.35))
    else:
        focus, others = CHARM_AFFINITY[slot]
        others = random.sample(others, 2)
        lines.append((focus, 1.0))
        if random.random() < second + 0.2:
            lines.append((others[0], 0.4))
            if random.random() < third * 0.6:
                lines.append((others[1], 0.3))
    if rarity >= 3 and random.random() < (rarity - 2) * 0.2:       # rare bonus: anything
        spare = [k for k in ATTRS if k not in [s for s, _ in lines]]
        lines.append((random.choice(spare), 0.25))
    stats = {}
    for i, (stat, share) in enumerate(lines):
        if random.random() < pct_chance * (1 if i == 0 else 0.6):
            size = pct_size * (1 if i == 0 else 0.5) * (1.6 if stat in WILD else 1)
            stats[stat + "_pct"] = max(1, round(size * random.uniform(0.85, 1.15)))
        else:
            stats[stat] = stat_value(stat, level, power, share)
    kind = random.choice(ITEM_KINDS[slot])
    return {"uid": random.getrandbits(40), "slot": slot, "kind": kind, "ilvl": level, "rarity": rarity,
            "stats": stats, "name": f"{name} {material(level)[1]} {kind}"}


def crown_relic():
    """The reward for beating the game: stronger than any dropped item (about 1.5x the best roll), far below admin gear."""
    return {"uid": random.getrandbits(40), "slot": "relic", "kind": "Crown", "ilvl": 22, "rarity": len(RARITIES) - 1,
            "name": "The Triune Crown", "crown": True,
            "stats": {"life": 400, "dmg": 70, "armor": 100, "aspd": 45, "magic": 62, "agility": 45, "divinity": 45}}


def dim_orb():
    return {"uid": random.getrandbits(40), "slot": "orb", "kind": "Orb", "ilvl": 1, "rarity": 0,
            "stats": {"magic": 5}, "name": "Dim Orb"}


def admin_gear():
    return {slot: {"uid": random.getrandbits(40), "slot": slot, "kind": ITEM_KINDS[slot][0], "ilvl": 19,
                   "rarity": len(RARITIES) - 1, "name": f"Prismatic {SLOT_NAMES[slot][0]}", "admin": True,
                   "stats": {"life": 20000, "dmg": 3000, "armor": 2000, "aspd": 25,
                             "magic": 2000, "agility": 50, "divinity": 30}} for slot in SLOTS}


def admin_hero(look=None):
    """Testing shortcut (type the code on the title screen): huge gear, story untouched."""
    h = Hero()
    if look:
        h.look.update(look)
    h.skill_points = 999
    h.gear = admin_gear()
    return h


def stat_text(key, value):
    stat = key.replace("_pct", "")
    if key.endswith("_pct"):
        return f"{ATTRS[stat][0]} +{value}%"
    if stat == "aspd":
        return f"Attack Speed +{value / 100:.2f}/s"
    return f"{ATTRS[stat][0]} +{value}"


def scrap_value(item):
    return round(RARITIES[item["rarity"]][7] * (1 + 0.08 * (item["ilvl"] - 1)))


class Storage:
    """Browser localStorage under pygbag, a JSON file next to the game on desktop."""
    web = sys.platform == "emscripten"

    @classmethod
    def path(cls):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), SAVE_FILE)

    @classmethod
    def read(cls):
        try:
            if cls.web:
                import platform
                text = platform.window.localStorage.getItem(SAVE_FILE)
            else:
                with open(cls.path(), encoding="utf-8") as f:
                    text = f.read()
            return json.loads(str(text)) if text else None
        except Exception:
            return None

    @classmethod
    def write(cls, data):
        try:
            text = json.dumps(data)
            if cls.web:
                import platform
                platform.window.localStorage.setItem(SAVE_FILE, text)
            else:
                with open(cls.path() + ".tmp", "w", encoding="utf-8") as f:
                    f.write(text)
                os.replace(cls.path() + ".tmp", cls.path())
            return True
        except Exception as error:
            print("Save failed:", error)
            return False


def h_bag(game):
    return game.hero.bag


def clean_item(item, slot=None):
    """A saved item with anything missing filled in, or None if it can't be used."""
    if not isinstance(item, dict) or item.get("slot") not in SLOTS or slot not in (None, item["slot"]):
        return None
    if not isinstance(item.get("stats"), dict):
        return None
    known = set(ATTRS) | {k + "_pct" for k in ATTRS}
    rarity = item.get("rarity", 0)
    rarity = max(0, min(len(RARITIES) - 1, rarity)) if isinstance(rarity, int) else 0
    kind = item.get("kind") if item.get("kind") in ITEM_KINDS[item["slot"]] or item.get("crown") or item.get("special") else ITEM_KINDS[item["slot"]][0]
    return {**item, "rarity": rarity, "kind": kind, "ilvl": item.get("ilvl", 1),
            "uid": item.get("uid") or random.getrandbits(40), "name": item.get("name") or f"{RARITIES[rarity][0]} {kind}",
            "stats": {k: v for k, v in item["stats"].items() if k in known and isinstance(v, (int, float))}}


def valid_reward(reward):
    if not isinstance(reward, list) or len(reward) != 3 or not isinstance(reward[2], str):
        return False
    if reward[0] == "attr":
        return isinstance(reward[1], int)
    return any((reward[0], reward[1]) == (r[0], r[1]) for r in list(FORGE_REWARDS) + list(FORGE_FIRST))


class Hero:
    SAVED = ("look", "level", "xp", "points", "skill_points", "skills", "spent", "gear", "bag", "waiting",
             "cleared", "shards", "scrap_bar", "fills", "reward", "boons", "peak", "tree", "recent", "seen", "counts", "achv")

    def __init__(self):
        self.look = {k: 0 for k in LOOK_OPTIONS}
        self.level, self.xp, self.points, self.skill_points = 1, 0, 0, 0
        self.skills = set()
        self.spent = {k: 0 for k in ATTRS}
        self.gear = {s: None for s in SLOTS}
        self.bag, self.waiting = [], []
        self.cleared, self.shards = set(), set()
        self.scrap_bar, self.fills = 0, 0
        self.reward = list(FORGE_FIRST[0])
        self.boons = {}
        self.peak = 1
        self.recent = []           # last few forge reward types
        self.seen = set()          # cutscenes (and the ending) already shown
        self.counts = {}           # lifetime numbers for achievements
        self.achv = set()          # achievements already earned
        self.tree = 4              # skill tree version

    def to_data(self):
        return {k: sorted(v) if isinstance(v, set) else v for k, v in ((k, getattr(self, k)) for k in self.SAVED)}

    @classmethod
    def from_data(cls, data):
        h = cls()
        if not isinstance(data, dict):
            return h
        for k in cls.SAVED:             # missing or wrongly shaped fields keep their defaults
            if k not in data:
                continue
            default, value = getattr(h, k), data[k]
            if isinstance(default, set):
                if isinstance(value, list):
                    setattr(h, k, {v for v in value if isinstance(v, (int, str))})
            elif isinstance(default, dict):
                if isinstance(value, dict):
                    setattr(h, k, {**default, **value})
            elif isinstance(default, list):
                if isinstance(value, list):
                    setattr(h, k, value)
            elif isinstance(value, (int, float)):
                setattr(h, k, value)
        h.look = {k: h.look[k] % len(LOOK_OPTIONS[k]) if isinstance(h.look[k], int) else 0 for k in LOOK_OPTIONS}
        h.spent = {k: h.spent[k] if isinstance(h.spent[k], int) else 0 for k in ATTRS}
        h.boons = {k: v for k, v in h.boons.items() if k.split("_")[0] in ATTRS and isinstance(v, (int, float))}
        h.gear = {s: clean_item(h.gear.get(s), s) for s in SLOTS}
        h.bag = [i for i in map(clean_item, h.bag) if i]
        h.waiting = [i for i in map(clean_item, h.waiting) if i]
        h.cleared &= set(range(len(NODES)))
        h.recent = [r for r in h.recent if isinstance(r, str)]
        h.shards &= {0, 1, 2}
        if not valid_reward(h.reward):
            h.reward = list(FORGE_FIRST[0]) if h.fills < 1 else h.next_reward()
        was = data.get("tree", 1)
        if was < 3:                # older trees are refunded in full so they can be re-spent
            first = {"1": 1, "2": 2, "3": 2, "4": 3, "5": 4}
            for k in h.skills:
                if k in ("shield", "dslash"):
                    cost = 1
                elif was == 1:
                    cost = first.get(k[-1], 0)
                elif k[0] in "vec":
                    cost = (2, 2, 3)[int(k[1]) - 1]
                else:
                    costs = (1, 1, 2, 2, 2, 3, 3, 4) if k[0] in "gt" else (1, 1, 2, 2, 3, 3, 4)
                    cost = costs[int(k[1]) - 1]
                h.skill_points += cost
            h.skills, h.tree = set(), 4
        elif was == 3:             # Double Slash moved onto the Might path
            if "dslash" in h.skills and "m1" not in h.skills:
                h.skills.discard("dslash")
                h.skill_points += 1
            h.tree = 4
        if h.reward and h.reward[0] == "attr":
            h.reward = ["attr", 5, "5 Attribute Points"]
        learned = set()
        for k in h.skills:
            k = SKILL_RENAMES.get(k, k)
            if k in SKILLS:
                learned.add(k)
            else:                        # removed skill: hand its points back
                h.skill_points += SKILL_REFUNDS.get(k, 1)
        h.skills = learned
        if "seen" not in data:     # older saves skip the scenes for things already done
            h.seen = {"intro"} | {f"shard{i}" for i in h.shards}
            if FINAL_NODE in h.cleared:
                h.seen |= {"ascension", "ending"}
        return h

    @property
    def fav(self):
        c = LOOK_OPTIONS["Favorite"][self.look["Favorite"]][1]
        return rainbow_color(6) if c == RAINBOW else c

    def xp_need(self):
        return round((24 + (self.level - 1) * 16 + (self.level - 1) ** 2 * 2) * 1.15)

    def gain_xp(self, amount):
        self.xp += amount
        ups = 0
        while self.xp >= self.xp_need():
            self.xp -= self.xp_need()
            self.level += 1
            self.points += POINTS_PER_LEVEL
            self.skill_points += self.level % SKILL_POINT_EVERY == 0
            ups += 1
        return ups

    def unlocked(self, n):
        req = NODES[n][5]
        if n == HOLE_NODE:
            return FINAL_NODE in self.cleared
        if n == FINAL_NODE:
            return len(self.shards) == 3
        return req is None or req in self.cleared

    def slot_open(self, slot):
        if slot not in SLOT_UNLOCK:
            return True
        kind, value, _ = SLOT_UNLOCK[slot]
        return value in self.cleared if kind == "node" else len(self.shards) >= value

    def open_slots(self):
        return [s for s in SLOTS if self.slot_open(s)]

    def visible_regions(self):
        return min(4, 1 + len(self.shards)) if len(self.shards) < 3 else 4

    # ---------- skills ----------
    def other_branches(self, branch):
        return sum(SKILLS[k][2] in BRANCH_DIR and SKILLS[k][2] != branch for k in self.skills)
    def skill_ready(self, key):
        _, _, branch, tier, _, needs, _, _ = SKILLS[key]
        if key in self.skills or (needs and not any(n in self.skills for n in needs)):
            return False
        if branch in SHARD_LINES:
            return SHARD_LINES[branch] in self.shards
        return branch == "Core" or self.other_branches(branch) >= TIER_GATE.get(tier, 0)

    def skill_seen(self, key):
        """A skill appears once it is owned or one step from being learned."""
        _, _, branch, _, _, needs, _, _ = SKILLS[key]
        if key in self.skills:
            return True
        if branch in SHARD_LINES and SHARD_LINES[branch] not in self.shards:
            return False
        return not needs or any(n in self.skills for n in needs)

    def spent_points(self):
        return sum(SKILLS[k][3] for k in self.skills)

    def respec_cost(self):
        return RESPEC_BASE + self.spent_points()

    def respec(self):
        if not self.skills or self.scrap_bar < self.respec_cost():
            return False
        self.scrap_bar -= self.respec_cost()
        self.skill_points += self.spent_points()
        self.skills = set()
        return True
    def learn(self, key):
        cost = SKILLS[key][3]
        if self.skill_ready(key) and self.skill_points >= cost:
            self.skill_points -= cost
            self.skills.add(key)
            return True
        return False

    def bonus(self, effect):
        return sum(SKILLS[k][6].get(effect, 0) for k in self.skills)

    def drop_level(self):
        return max([NODES[n][4] for n in self.cleared] + [1])

    def give(self, item):
        self.counts["best"] = max(self.counts.get("best", 0), item["rarity"])
        (self.bag if len(self.bag) < BAG_SIZE else self.waiting).append(item)

    def refill(self):
        while self.waiting and len(self.bag) < BAG_SIZE:
            self.bag.append(self.waiting.pop(0))

    # ---------- derived stats ----------
    def stats(self, gear=None, extra=None):
        gear = gear or self.gear
        total = {}
        for source in [i["stats"] for i in gear.values() if i] + [self.boons]:
            for k, v in source.items():
                total[k] = total.get(k, 0) + v
        s = {}
        for k, info in ATTRS.items():
            flat = total.get(k, 0) + self.bonus(k)
            pct = 1 + (total.get(k + "_pct", 0) + self.bonus(k + "_pct")) / 100
            gain = (self.spent[k] + (extra == k)) * info[2]
            if k == "aspd":
                s[k] = BASE[k] * (1 + (gain + flat) / 100) * pct
            else:
                s[k] = round((BASE[k] + gain + flat) * pct)
        s["crit"] = min(100, round(BASE["crit"] + s["divinity"] * 0.12 + self.bonus("crit")))
        s["critx"] = CRIT_MULT + self.bonus("critx")
        s["luck"] = s["divinity"] / (s["divinity"] + 120) + self.bonus("loot")
        s["dodge"] = min(0.6, s["agility"] / (s["agility"] + DODGE_K) + self.bonus("dodge"))
        s["every"] = 2 if self.bonus("flurry") else 3 if self.bonus("every") else 0
        s["shield"] = 0
        if "shield" in self.skills:
            s["shield"] = round(s["life"] * SHIELD_SIZE * (1 + self.bonus("shield_pct") / 100))
            s["life"] = round(s["life"] * (1 - SHIELD_COST))
        s["reduce"] = s["armor"] / (s["armor"] + ARMOR_K)
        hit = s["dmg"] * (1 + s["crit"] / 100 * (s["critx"] - 1 + self.bonus("smite"))) + s["magic"] * 1.15
        s["dps"] = hit * s["aspd"]
        if s["every"]:
            s["dps"] *= 1 + 1 / s["every"]
        s["dps"] *= 1 + self.bonus("execute") * 0.3 + self.bonus("rage") * 0.35 + self.bonus("cleave") * 0.25 + self.bonus("neighbor") * 0.5 + self.bonus("crowd") * 0.4
        s["ehp"] = s["life"] / (1 - s["reduce"]) / (1 - s["dodge"]) + s["shield"] * 0.8
        return s

    def power(self, st=None):
        st = st or self.stats()
        return round(math.sqrt(st["dps"] * st["ehp"]))

    def compare(self, item):
        """Judges the final stats (percent bonuses included), weighing Life over Armor and Magic over Agility or Divinity."""
        old, new = self.stats(), self.stats({**self.gear, item["slot"]: item})
        d = [new["dps"] - old["dps"], new["ehp"] - old["ehp"], (new["luck"] - old["luck"]) * 100]
        smite = self.bonus("smite")

        def ln(a, b):
            return math.log(max(a, 0.01) / max(b, 0.01))

        def crit(st):
            return 1 + st["crit"] / 100 * (st["critx"] - 1 + smite)

        def share(st):
            phys = st["dmg"] * crit(st)
            return phys / max(1, phys + st["magic"] * 1.15)
        w = (share(old) + share(new)) / 2          # how much of the damage is physical
        parts = [
            ln(new["dmg"], old["dmg"]) * w,
            ln(new["magic"] + 1, old["magic"] + 1) * (1 - w) * 1.3,
            ln(new["aspd"], old["aspd"]),
            ln(crit(new), crit(old)) * 0.5,                 # Divinity's crits
            d[2] * 0.0015 * 100 / 100,                      # Divinity's luck
            ln(new["life"] + new["shield"] * 0.8, old["life"] + old["shield"] * 0.8),
            ln(1 / (1 - new["reduce"]), 1 / (1 - old["reduce"])) * 0.85,
            ln(1 / (1 - new["dodge"]), 1 / (1 - old["dodge"])) * 0.6,
        ]
        gain, loss = sum(x for x in parts if x > 0), -sum(x for x in parts if x < 0)
        if gain < 0.004 and loss < 0.004:
            return d, "SAME", (170, 170, 180)
        if gain >= loss * VERDICT_RATIO:
            return d, "BETTER", (110, 230, 110)
        if loss >= gain * VERDICT_RATIO:
            return d, "WORSE", (240, 100, 100)
        return d, "MIXED", (250, 210, 90)

    def equip(self, item):
        self.bag.remove(item)
        old = self.gear[item["slot"]]
        self.gear[item["slot"]] = item
        if old:
            self.bag.append(old)
        self.refill()

    def unequip(self, slot):
        if self.gear[slot]:
            self.give(self.gear[slot])
            self.gear[slot] = None

    # ---------- forge ----------
    def next_reward(self):
        """Never the same type twice running; recent types are rarer and an overdue skill point is likelier."""
        pool = [r for r in FORGE_REWARDS if r[0] != "items" or self.slot_open(r[1])]
        weights = dict(FORGE_KINDS)
        if "skill" not in self.recent:
            weights["skill"] *= 2.5
        if len(self.recent) > 1 and self.recent[-2] in weights:
            weights[self.recent[-2]] *= 0.5
        if self.recent:
            weights.pop(self.recent[-1], None)
        kind = random.choices(list(weights), list(weights.values()))[0]
        choices = [r for r in pool if r[0] == kind]
        return list(random.choices(choices, [r[3] for r in choices])[0][:3])

    def forge_goal(self):
        return 40 + 14 * self.fills

    def forge_ready(self):
        return self.scrap_bar >= self.forge_goal()

    def scrap(self, item):
        self.bag.remove(item)
        self.counts["scrapped"] = self.counts.get("scrapped", 0) + 1
        value = round(scrap_value(item) * (1 + self.bonus("scrap")))
        self.scrap_bar += value
        self.refill()
        return value

    def forge_level(self):
        """Forge items come from the loot pool of the furthest stage you are fighting."""
        return max(self.peak, self.drop_level())

    def forge_luck(self):
        return min(1.5, 0.04 * self.fills)

    def claim(self):
        """Collect the displayed forge reward (only when the bar is full)."""
        if not self.forge_ready():
            return None
        self.scrap_bar -= self.forge_goal()
        self.fills += 1
        kind, arg, label = self.reward
        level, luck = self.forge_level(), self.forge_luck()
        if kind == "attr":
            self.points += arg
        elif kind == "skill":
            self.skill_points += arg
        elif kind == "orb":
            self.give(dim_orb())
        elif kind == "elixir":
            self.boons[arg] = self.boons.get(arg, 0) + 4
        elif kind == "cache":
            rarity = min(4, len(drop_weights(level)))
            self.give(make_item(level, rarity=rarity, slots=self.open_slots()))
        else:
            for _ in range(5):
                self.give(make_item(level, arg, luck=luck))
        self.recent = (self.recent + [kind])[-3:]
        if self.fills < len(FORGE_FIRST):
            self.reward = list(FORGE_FIRST[self.fills])
        else:
            self.reward = self.next_reward()
        return label


# ===================== ENERGY SHIELD ART =====================
BW, BH = 58, 64                                   # bubble pixel size (drawn at 2x)
CRACKS = [[(40, 6), (36, 14), (41, 20), (35, 27)], [(36, 14), (29, 17)], [(8, 40), (15, 37), (17, 45), (24, 48)],
          [(52, 38), (45, 41), (47, 49), (41, 54)], [(15, 37), (12, 29)]]


def _inside(x, y):
    return ((x + .5 - BW / 2) / (BW / 2)) ** 2 + ((y + .5 - BH / 2) / (BH / 2)) ** 2


def bubble_base():
    if "bubble" not in _cache:
        s = pygame.Surface((BW, BH), pygame.SRCALPHA)
        for y in range(BH):
            for x in range(BW):
                d = _inside(x, y)
                if d > 1:
                    continue
                lit = max(0, ((BW / 2 - x) + (BH / 2 - y)) / (BW / 2 + BH / 2))   # light from top left
                if d > .9:
                    s.set_at((x, y), (int(90 + 165 * lit), int(180 + 75 * lit), 255, 225))
                elif d > .78:
                    s.set_at((x, y), (110, 195, 255, 105 if (x + y) % 2 else 45))
                else:
                    s.set_at((x, y), (90, 170, 255, 22))
        for x, y in ((12, 15), (13, 14), (14, 13), (15, 12), (16, 11), (17, 11), (11, 17), (11, 18), (44, 52), (45, 51)):
            s.set_at((x, y), (240, 252, 255, 235))
        _cache["bubble"] = s
    return _cache["bubble"]


def _shield_pts(k):
    """A heater shield: flat top, straight shoulders, sides curving down to a point."""
    cx, cy = BW / 2, BH / 2
    hw, ht = (BW / 2 - 1) * k, (BH / 2 - 1) * k
    top, bot = cy - ht, cy + ht
    side = top + (bot - top) * .4
    right = [(cx + hw * (1 - (i / 12) ** 1.8), side + (bot - side) * i / 12) for i in range(13)]
    left = [(2 * cx - x, y) for x, y in reversed(right)]
    return [(cx - hw, top), (cx + hw, top)] + right + left


def _shield_mask(k):
    key = ("shieldmask", k)
    if key not in _cache:
        sf = pygame.Surface((BW, BH), pygame.SRCALPHA)
        pygame.draw.polygon(sf, (255, 255, 255, 255), _shield_pts(k))
        _cache[key] = pygame.mask.from_surface(sf)
    return _cache[key]


def shield_base():
    if "shieldbase" not in _cache:
        img = pygame.Surface((BW, BH), pygame.SRCALPHA)
        outer, mid, inner = _shield_mask(1.0), _shield_mask(.95), _shield_mask(.86)
        for y in range(BH):
            for x in range(BW):
                if not outer.get_at((x, y)):
                    continue
                lit = max(0, ((BW / 2 - x) + (BH / 2 - y)) / (BW / 2 + BH / 2))
                if not mid.get_at((x, y)):
                    img.set_at((x, y), (190, 235, 250, 215))                       # pale outer skin
                elif not inner.get_at((x, y)):
                    img.set_at((x, y), (int(60 + 120 * lit), int(185 + 60 * lit), 255, 250))   # bright rim
                elif (y < BH * .27 or y > BH * .66) and (x + y + (y // 3 % 2) * 2) % 5 == 0:
                    img.set_at((x, y), (130, 220, 255, 150))                       # hatched glass
                else:
                    img.set_at((x, y), (90, 170, 255, 26))
        for x, y in ((12, 10), (13, 9), (14, 8), (15, 8), (10, 14), (10, 15)):
            img.set_at((x, y), (240, 252, 255, 235))
        _cache["shieldbase"] = img
    return _cache["shieldbase"]


def draw_bubble(s, cx, bottom, frac, t, ripples):
    """The Energy Shield: a heater shield standing behind the hero, drawn before him."""
    img = shield_base().copy()
    outer, inner = _shield_mask(1.0), _shield_mask(.9)
    band = int(t * 55) % 190 - 30                 # diagonal shimmer sweeping across
    for x in range(BW):
        for k, a in ((0, 150), (1, 90), (5, 60)):
            y = band - x + k
            if 0 <= y < BH and inner.get_at((x, y)):
                img.set_at((x, y), (200, 240, 255, a))
    for px, py, age in ripples:
        for r, a in ((age * 46, 255), (age * 46 - 5, 140)):
            for i in range(40):
                x, y = int(px + math.cos(i * .157) * r), int(py + math.sin(i * .157) * r)
                if r > 0 and 0 <= x < BW and 0 <= y < BH and outer.get_at((x, y)):
                    img.set_at((x, y), (235, 250, 255, int(a * max(0, 1 - age / .45))))
    alpha = 255
    if frac < .35:                                # failing: cracks and flicker
        for line in CRACKS[:3 if frac > .18 else 5]:
            pygame.draw.lines(img, (255, 255, 255, 235), False, line)
        alpha = 90 if math.sin(t * 31) + math.sin(t * 13) > .7 else 230
    img = pygame.transform.scale(img, (BW * 2, BH * 2))
    img.set_alpha(alpha)
    s.blit(img, img.get_rect(midbottom=(cx, bottom)))


SLASH_TIME = 0.24
LEGENDARY = 4             # Royal and above get sparks
CAST_TIME = 0.9           # shard ability animation
JEWEL_TIME = 1.7


SLASH_SIZE = (.6, .72, .84, .92, 1.0, 1.2, 1.35)     # grey hits are small, Royal is the classic size, Mythical and Holy grow


def draw_slash(s, kind, x, y, k, n, rarity=0):
    """Hit effect by weapon tier: smaller for plain weapons, the classic look at Royal, then fire (Mythical) and holy light (Holy)."""
    size = SLASH_SIZE[min(rarity, 6)]
    if size == 1.0:
        _draw_slash(s, kind, x, y, k, n, rarity)
    else:
        tmp = pygame.Surface((180, 180), pygame.SRCALPHA)
        _draw_slash(tmp, kind, 90, 90, k, n, rarity)
        tmp = pygame.transform.scale(tmp, (int(180 * size), int(180 * size)))
        s.blit(tmp, tmp.get_rect(center=(int(x), int(y))))
    fade = 1 - k
    if rarity == 5:                                   # Mythical: a shockwave of fire, rising embers and flame licks
        pygame.draw.circle(s, (255, 90, 40), (int(x), int(y)), int(10 + 56 * k), 2)
        pygame.draw.circle(s, (255, 190, 80), (int(x), int(y)), int(4 + 34 * k), 1)
        for i in range(12):
            a = i * math.tau / 12 + n
            d = 14 + 40 * k + (i % 3) * 5
            ex, ey = x + math.cos(a) * d, y + math.sin(a) * d * .7 - 26 * k * (1 + i % 2)
            s.fill((255, 210, 90) if i % 2 else (255, 80, 40), (int(ex), int(ey), max(1, int(4 * fade)), max(1, int(4 * fade))))
        for i in range(6):
            a = i * math.tau / 6 + k * 2
            pygame.draw.line(s, (255, 140, 50), (x + math.cos(a) * 12, y + math.sin(a) * 12),
                             (x + math.cos(a) * (22 + 30 * k), y + math.sin(a) * (22 + 30 * k)), 2)
    elif rarity >= 6:                                 # Holy: a burst of light, radiant rays, haloes and bright four-point stars
        if k < .3:
            pygame.draw.circle(s, (255, 255, 235), (int(x), int(y)), int(26 * (1 - k / .3)))
        for i in range(14):
            a = i * math.tau / 14 + n * .2
            r0, r1 = 10 + 8 * k, 30 + 62 * k * (1 + (i % 2) * .4)
            pygame.draw.line(s, (255, 250, 200) if i % 2 else (255, 255, 255),
                             (x + math.cos(a) * r0, y + math.sin(a) * r0), (x + math.cos(a) * r1, y + math.sin(a) * r1), 2 if i % 2 else 1)
        pygame.draw.circle(s, (255, 240, 170), (int(x), int(y)), int(12 + 62 * k), 2)
        pygame.draw.circle(s, (255, 255, 255), (int(x), int(y)), int(6 + 40 * k), 1)
        for i in range(6):
            a, d = i * math.tau / 6 + k * 3, 24 + 40 * k
            draw_twinkle(s, x + math.cos(a) * d, y + math.sin(a) * d * .8, max(2, int(9 * fade)), (255, 255, 255))


def _vine(s, pts, width, dark, light, thorns=True):
    """A tapered, thorny tendril through the given points."""
    n = len(pts) - 1
    for i in range(n):
        w = max(1, round(width * (1 - i / (n + 1))))
        pygame.draw.line(s, dark, pts[i], pts[i + 1], w)
        pygame.draw.circle(s, dark, (int(pts[i + 1][0]), int(pts[i + 1][1])), w // 2)
        if w > 2:
            pygame.draw.line(s, light, (pts[i][0], pts[i][1] - 1), (pts[i + 1][0], pts[i + 1][1] - 1), 1)
        if thorns and i % 2:
            x, y = pts[i]
            tip = (x + (i % 4) - 1, y - w // 2 - 3)
            pygame.draw.polygon(s, (222, 205, 150), [(x - 1, y - w // 2), (x + 1, y - w // 2), tip])
            pygame.draw.line(s, (150, 124, 82), (x + 1, y - w // 2), tip)                      # shaded side
            s.set_at((int(tip[0]), int(tip[1])), (255, 246, 205))                               # lit tip


def _curve(a, b, c, n=9):
    return [tuple((1 - k) ** 2 * a[j] + 2 * (1 - k) * k * b[j] + k * k * c[j] for j in (0, 1))
            for k in (i / n for i in range(n + 1))]


def _mix(a, b, k):
    k = max(0.0, min(1.0, k))
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def boss_frame(slot, fn, t, wind, slam, rage, frac, flash=False):
    """Boss art is costly, so it is redrawn at 12 fps and reused in between."""
    key = (int(t * 12), round(wind * 12), round(slam * 12), rage, round(frac * 40), flash)
    last = _frames.get(slot)
    if not last or last[0] != key:
        last = _frames[slot] = (key, fn(key[0] / 12, wind, slam, rage, frac, flash))
    return last[1]


def thornlord_image(t, wind, slam, rage, frac, flash=False, die=0.0):
    """Layered and redrawn each frame at half size: roots, mantle, arms, trunk, head, crown, jewel.
    wind 0..1 raises the arms, slam 0..1 brings them down, rage is the boss phase."""
    s = pygame.Surface((76, 62), pygame.SRCALPHA)
    dark, vine, leaf, leaf2 = (38, 78, 40), (86, 142, 62), (52, 112, 54), (92, 160, 66)
    bark, bark2, bark3 = (92, 62, 40), (128, 90, 56), (64, 42, 30)
    breathe = round(math.sin(t * 2.1) * 1.2)
    sag = min(1.0, die * 2)                                     # dying: everything wilts, droops and goes slack
    if die:
        wl = min(1.0, die * 1.6)
        dark, vine, leaf, leaf2 = (_mix(c, w, wl) for c, w in zip((dark, vine, leaf, leaf2), ((58, 50, 34), (122, 106, 58), (104, 92, 48), (150, 128, 66))))
        bark2, bark3 = _mix(bark2, (96, 80, 62), wl), _mix(bark3, (46, 36, 30), wl)
        wind, slam, breathe = 0, max(slam, sag), round(sag * 2)
    for i, side in enumerate((-1, -1, -1, 1, 1, 1)):          # swaying ground tendrils
        reach = (16 + (i % 3) * 9) * (1 - .45 * sag)
        sway = math.sin(t * 2.4 + i * 1.7) * 4 * (1 - sag)
        _vine(s, _curve((38 + side * 7, 55), (38 + side * reach * .7, 60 + sway * .3),
                        (38 + side * reach + sway, 59 - (i % 3 == 2) * 7 + sway)), 4, dark, vine, i % 2 == 0)
    for i, (x, y, r) in enumerate(((22, 28, 11), (54, 28, 11), (28, 20, 9), (48, 20, 9), (19, 37, 7), (57, 37, 7))):
        y += round(math.sin(t * 1.7 + i) * 1.2)                # leaf mantle
        pygame.draw.circle(s, leaf, (x, y), r)
        pygame.draw.circle(s, leaf2, (x - 2, y - 3), r // 2)
    for side in (-1, 1):                                       # vine arms
        rest = (38 + side * 29, 44 + math.sin(t * 2 + side) * 3)
        high = (38 + side * 25, 5 + math.sin(t * 26) * 1.5 * wind)
        low = (38 + side * 16 - 16, 56)
        hand = tuple(rest[j] + (high[j] - rest[j]) * wind for j in (0, 1))
        hand = tuple(hand[j] + (low[j] - hand[j]) * slam for j in (0, 1))
        elbow = (38 + side * 30, 26 + 14 * slam - 6 * wind)
        _vine(s, _curve((38 + side * 10, 30 + breathe), elbow, hand), 7, bark3, bark2)
        for dx, dy in ((-3, 3), (0, 5), (3, 3)):               # claws
            pygame.draw.line(s, bark3, hand, (hand[0] + dx, hand[1] + dy), 2)
    pygame.draw.polygon(s, bark, [(28, 24 + breathe), (48, 24 + breathe), (52, 44), (57, 57), (46, 53), (42, 58),
                                  (38, 52), (33, 58), (29, 53), (19, 57), (24, 44)])          # trunk and root legs
    for x, y0, y1 in ((30, 33, 50), (45, 31, 48), (38, 42, 51), (50, 45, 53)):
        pygame.draw.line(s, bark3, (x, y0), (x - 2, y1), 2)
        pygame.draw.line(s, bark2, (x + 2, y0), (x, y1 - 3), 1)
    pygame.draw.polygon(s, leaf, [(27, 38), (38, 35), (49, 38), (44, 42), (38, 39), (32, 42)])  # moss belt
    hy = breathe + round(sag * 3)
    pygame.draw.ellipse(s, bark2, (27, 13 + hy, 22, 20))       # head
    pygame.draw.polygon(s, bark3, [(29, 17 + hy), (47, 17 + hy), (44, 20 + hy), (38, 19 + hy), (32, 20 + hy)])
    for side in (-1, 1):                                       # bramble antlers
        base = (38 + side * 10, 18 + hy)
        tip = (38 + side * (23 - 5 * sag), 5 + hy + math.sin(t * 1.5 + side) * 1.5 + 11 * sag)
        _vine(s, _curve(base, (38 + side * 21, 18 + hy), tip, 6), 3, bark3, bark2)
    eye = (255, 90, 60) if rage >= 3 else (255, 214, 70)
    if wind > 0 and int(t * 14) % 2:
        eye = (255, 245, 190)
    if die:                                                     # the yellow eyes gutter out to dead grey
        eye = _mix((255, 214, 70), (62, 62, 70), (die - .05) / .35)
    for side in (-1, 1):
        pygame.draw.polygon(s, eye, [(38 + side * 8, 21 + hy), (38 + side * 3, 23 + hy), (38 + side * 7, 25 + hy)])
    mouth = 3 + round(3 * max(wind, slam))
    pygame.draw.polygon(s, (30, 18, 16), [(32, 27 + hy), (35, 29 + hy), (38, 27 + hy), (41, 29 + hy), (44, 27 + hy),
                                          (41, 28 + mouth + hy), (35, 28 + mouth + hy)])
    pygame.draw.polygon(s, (236, 190, 62), [(29, 15 + hy), (29, 5 + hy), (33, 9 + hy), (38, 2 + hy), (43, 9 + hy),
                                            (47, 5 + hy), (47, 15 + hy)])                     # crown
    for x0, x1, tip_y in ((29, 33, 5), (33, 38, 2), (38, 43, 9), (43, 47, 5)):               # shadow on each point's right face
        pygame.draw.polygon(s, (186, 134, 42), [((x0 + x1) // 2 + 1, tip_y + 3 + hy), (x1, 15 + hy), ((x0 + x1) // 2, 15 + hy)])
    pygame.draw.rect(s, (176, 124, 38), (29, 13 + hy, 18, 2))                                  # band
    for x in (30, 34, 40, 45):
        s.set_at((x, 13 + hy), (255, 244, 170))                                                 # rivets catch the light
    pygame.draw.line(s, (255, 232, 140), (30, 12 + hy), (46, 12 + hy))
    pygame.draw.line(s, (255, 244, 180), (29, 6 + hy), (29, 12 + hy))
    if frac > 0:
        draw_shard(s, 38, 10 + hy, 0, True, 6)
    return finish_boss(s, None, (38, 10 + hy), 0, frac, t, flash)


def finish_boss(s, behind, jewel, shard, frac, t, flash, extra=()):
    """Outline the half-size layers, double them and add the jewel's glow (stronger as HP falls)."""
    w, h = s.get_size()
    edge = pygame.mask.from_surface(s).to_surface(setcolor=(18, 14, 24, 255), unsetcolor=(0, 0, 0, 0))
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    if behind:
        out.blit(behind, (0, 0))
    for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        out.blit(edge, d)
    out.blit(s, (0, 0))
    if flash:
        out.fill((200, 200, 200), special_flags=pygame.BLEND_RGB_ADD)
    out = pygame.transform.scale(out, (w * 2, h * 2))
    for jewel, shard in ([(jewel, shard)] if jewel else []) + list(extra):
        if frac <= 0:
            break
        glow = 1 - frac
        r = int(7 + (15 if not extra else 9) * glow + math.sin(t * (4 + 8 * glow) + shard) * 2)
        halo = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        for k in (1.0, .7, .42):
            pygame.draw.circle(halo, (*SHARD_COLORS[shard], int(26 + 70 * glow)), (r, r), int(r * k))
        out.blit(halo, (jewel[0] * 2 - r, jewel[1] * 2 - r))
    return out


def _mouth(wind, blast):
    """Tyrant mouth offset in half-size pixels: rears back on the inhale, thrusts forward to breathe."""
    return round(5 * wind - 11 * blast), round(-5 * wind + 3 * blast)


def tyrant_image(t, wind, blast, rage, frac, flash=False, die=0.0):
    """Layers: smoke, volcano shoulders, arms, basalt body, glowing cracks, head, crown, jewel, embers."""
    s = pygame.Surface((76, 62), pygame.SRCALPHA)
    smoke = pygame.Surface((76, 62), pygame.SRCALPHA)
    rock, rock2, rock3 = (74, 52, 56), (106, 74, 70), (48, 32, 40)
    pulse = (math.sin(t * 3) + 1) / 2
    heat = max(wind, blast, .5 if rage >= 3 else 0)
    lava = (255, int(105 + 80 * pulse + 70 * heat), int(30 + 60 * heat))
    cool = min(1.0, die * 2.0)
    if die:                                                     # dying: a last flare, then the fire drains out of the cracks
        lava = _mix((255, 245, 200), _mix(lava, (66, 34, 32), cool), die * 9 - .2 if die < .12 else 1)
        rock, rock2, rock3 = (_mix(c, g, cool * .6) for c, g in zip((rock, rock2, rock3), ((60, 56, 60), (88, 82, 84), (40, 36, 42))))
        wind = blast = 0
    breathe = round(math.sin(t * 2) * 1.2 - 2 * wind) + round(3 * cool)
    peak = 7 + breathe // 2
    for side, cx in ((-1, 11), (1, 65)):                       # smoke from both craters, behind the cones
        for i in range(7 + int(6 * wind)):
            k = (t * (.45 + wind * .5) + i / 7 + (side > 0) * .13) % 1
            g = 58 + int(52 * k)
            pygame.draw.circle(smoke, (g, g - 6, g + 2, int(200 * (1 - k) ** 1.2)),
                               (int(cx + side * k * 9 + math.sin(t * 1.6 + i * 2) * 3), int(peak - 1 - k * 10)), int(3 + 4 * k))
    for side, cx in ((-1, 11), (1, 65)):                       # volcanoes rising from his back
        base = 36
        pygame.draw.polygon(s, rock3, [(cx - 4, peak), (cx + 4, peak), (cx + 13, base), (cx - 13, base)])
        pygame.draw.polygon(s, rock2, [(cx - 4, peak), (cx, peak), (cx - 2, base), (cx - 13, base)])    # lit flank
        pygame.draw.polygon(s, dim(rock3, .7), [(cx + 4, peak), (cx + 13, base), (cx + 8, base)])      # shaded flank
        for d in (-9, -3, 8):
            pygame.draw.line(s, dim(rock3, .75), (cx + d * .35, peak + 2), (cx + d, base), 1)             # ridges
        pygame.draw.ellipse(s, dim(lava, .6), (cx - 5, peak - 2, 10, 5))
        pygame.draw.ellipse(s, (255, 235, 140), (cx - 3, peak - 1, 6, 3))                                        # crater
        trail = [(cx + side * 2, peak + 2), (cx + side * 4, peak + 9), (cx + side * 3, peak + 14), (cx + side * 8, base - 2)]
        pygame.draw.lines(s, dim(lava, .55), False, trail, 3)
        pygame.draw.lines(s, lava, False, trail, 1)                                                   # lava running down
    for side in (-1, 1):                                       # arms and fists
        swing = round(math.sin(t * 1.8 + side) * 2)
        fx, fy = 38 + side * (28 - round(4 * cool)), 47 + swing - round(5 * wind) + round(7 * cool)
        pygame.draw.line(s, rock, (38 + side * 19, 32 + breathe), (fx, fy), 9)
        pygame.draw.line(s, lava, (38 + side * 21, 34 + breathe), (fx - side * 2, fy - 3), 1)
        pygame.draw.circle(s, rock2, (fx, fy + 3), 7)
        for dx in (-3, 0, 3):
            pygame.draw.line(s, rock3, (fx + dx, fy + 5), (fx + dx, fy + 9), 2)
    for side in (-1, 1):                                       # legs
        pygame.draw.polygon(s, rock3, [(38 + side * 5, 46), (38 + side * 17, 46), (38 + side * 19, 61), (38 + side * 6, 61)])
    pygame.draw.polygon(s, rock, [(22, 27 + breathe), (54, 27 + breathe), (50, 45), (46, 53), (30, 53), (26, 45)])
    pygame.draw.polygon(s, rock2, [(24, 29 + breathe), (36, 29 + breathe), (33, 38), (27, 40)])
    cracks = ([(38, 30), (35, 36), (40, 41), (36, 46), (39, 52)], [(35, 36), (28, 38), (26, 43)],
              [(40, 41), (47, 39), (50, 33)], [(36, 46), (31, 49)])
    for line in cracks:                                        # molten cracks
        pts = [(x, y + breathe // 2) for x, y in line]
        pygame.draw.lines(s, (170, 60, 30), False, pts, 3)
        pygame.draw.lines(s, lava, False, pts, 1)
    if wind > .1:
        pygame.draw.circle(s, lava, (38, 39), int(2 + 5 * wind))
        pygame.draw.circle(s, (255, 244, 190), (38, 39), int(3 * wind))
    for i, (dx, dy) in enumerate(((35, 36), (36, 46), (38 - 28 - 1, 56), (38 + 28 + 1, 56))):      # lava drips
        k = (t * .7 + i * .29) % 1
        fall = k * k * 12
        x, y = dx + (i > 1) * 0, dy + breathe // 2
        if i > 1:
            y = 47 + 9 + round(math.sin(t * 1.8 + (-1 if i == 2 else 1)) * 2) - round(5 * wind)
        s.fill(dim(lava, .8), (x, y, 1, 1 + int(k * 3)))                                          # bead stretches, then falls
        if k > .55:
            s.fill(lava, (x, y + int(fall) + 2, 1, 2))
    mx, my = _mouth(wind, blast)
    hx, hy = 38 + mx, 21 + my + breathe // 2
    for side in (-1, 1):                                       # horns
        pygame.draw.polygon(s, (222, 196, 160), [(hx + side * 8, hy - 3), (hx + side * 17, hy - 6),
                                                 (hx + side * 19, hy - 14), (hx + side * 14, hy - 8), (hx + side * 7, hy - 8)])
    pygame.draw.polygon(s, rock2, [(hx - 10, hy - 8), (hx + 10, hy - 8), (hx + 11, hy + 3), (hx + 5, hy + 9),
                                   (hx - 5, hy + 9), (hx - 11, hy + 3)])
    pygame.draw.polygon(s, rock3, [(hx - 10, hy - 5), (hx - 1, hy - 2), (hx + 10, hy - 5), (hx + 9, hy - 2),
                                   (hx, hy), (hx - 9, hy - 2)])
    eye = (255, 250, 200) if wind or blast or rage >= 3 else (255, 190, 50)
    if die:
        eye = _mix((255, 220, 120), (66, 62, 70), (die - .05) / .35)
    for side in (-1, 1):
        pygame.draw.polygon(s, eye, [(hx + side * 8, hy - 3), (hx + side * 3, hy - 1), (hx + side * 7, hy + 1)])
    jaw = 2 + round(7 * blast + 2 * wind) + round(6 * cool)
    pygame.draw.polygon(s, lava, [(hx - 6, hy + 3), (hx + 6, hy + 3), (hx + 4, hy + 3 + jaw), (hx - 4, hy + 3 + jaw)])
    for dx in (-4, 0, 4):
        pygame.draw.polygon(s, (240, 225, 200), [(hx + dx - 1, hy + 3), (hx + dx + 1, hy + 3), (hx + dx, hy + 6)])
    pygame.draw.polygon(s, rock3, [(hx - 5, hy + 4 + jaw), (hx + 5, hy + 4 + jaw), (hx + 3, hy + 7 + jaw), (hx - 3, hy + 7 + jaw)])
    cy = hy - 7
    pygame.draw.polygon(s, (232, 170, 54), [(hx - 9, cy), (hx - 9, cy - 9), (hx - 5, cy - 5), (hx, cy - 12),
                                            (hx + 5, cy - 5), (hx + 9, cy - 9), (hx + 9, cy)])
    pygame.draw.line(s, (255, 222, 120), (hx - 8, cy - 1), (hx + 8, cy - 1))
    if frac > 0:
        draw_shard(s, hx, cy - 4, 1, True, 6)
    for i in range(7):                                         # drifting embers
        k = (t * .7 + i * .31) % 1
        s.fill((255, 150 + int(90 * k), 50), (8 + (i * 23) % 60, int(52 - k * 44), 1, 2))
    return finish_boss(s, smoke, (hx, cy - 4), 1, frac, t, flash)


def draw_flame(s, hx, hy, bx, by, k, blast, after, origin=None):
    """Inhale: motes rush into the mouth. Breath: a widening cone of pixel fire."""
    t = pygame.time.get_ticks() / 1000
    mx, my = _mouth(1.0 if blast <= 0 else 0, min(1, blast * 5))
    x0, y0 = origin or (bx + mx * 2, by - 124 + (21 + my + 6) * 2 + 4)
    if blast <= 0:
        for i in range(26):
            p = (t * 1.7 + i * .137) % 1
            a = i * 2.4
            d = (1 - p) * 62 * (.4 + .6 * k)
            s.fill((255, 150 + (i * 31) % 100, 50), (int(x0 + math.cos(a) * d), int(y0 + math.sin(a) * d * .8), 3, 3))
        return
    if after >= .7:
        return
    tx, ty = hx - 10, hy - 52
    reach = min(1, blast * 4)
    for i in range(190):
        p = (t * 2.6 + i * .6180339) % 1
        if p > reach or p < after * 1.4:
            continue
        lick = .6 + .4 * math.sin(t * 7 + i * .37)
        spread = ((i * .754877) % 1 - .5) * (4 + 40 * p) * lick
        wave = math.sin(t * 11 - p * 10) * 13 * p + math.sin(t * 5.3 + p * 17) * 7 * p
        tongue = -(14 + 10 * math.sin(t * 9 + i)) * p * (1 - p) * 4 if i % 5 == 0 else 0
        x = x0 + (tx - x0) * p + math.sin(t * 20 + i) * 2
        y = y0 + (ty - y0) * p + spread + wave + tongue - 10 * p * (1 - p)
        col = ((255, 250, 200) if p < .2 else (255, 205, 70) if p < .45 else (255, 130, 40) if p < .75 else (215, 60, 35))
        size = int(3 + 7 * math.sin(math.pi * min(1, p * 1.15)) + 2 * p)
        s.fill(col, (int(x) - size // 2, int(y) - size // 2, size, size))


def draw_root_attack(s, hx, hy, bx, by, k, slam, after):
    """Roots burst up around the hero (k 0..1), then a vine slams down from the boss (slam 0..1)."""
    if k > .35:
        rise = min(1, (k - .35) / .55)
        fade = 1 - after
        for i, dx in enumerate((-52, -34, -16, 24, 42, 58)):
            h = (24 + (i * 13) % 26) * min(1, max(0, rise * 1.5 - (i % 3) * .2)) * fade
            if h > 2:
                top = (hx + dx + math.sin(i * 2.3) * 9, hy + 6 - h)
                _vine(s, _curve((hx + dx, hy + 6), (hx + dx - 8 + i * 3, hy - h * .5), top, 7), 7,
                      (70, 48, 30), (128, 96, 58))
            s.fill((140, 110, 70), (int(hx + dx - 6 + math.sin(k * 40 + i) * 4), int(hy + 2), 4, 3))
    if slam > 0 and after < .6:
        tip = (bx + (hx - bx) * min(1, slam * 1.15), by - 70 + (hy - 24 - by + 70) * slam ** 2)
        _vine(s, _curve((bx - 30, by - 60), ((bx + hx) / 2, by - 150 + 90 * slam), tip, 14), 15,
              (30, 66, 34), (96, 160, 66))
    if 0 < after < .6:
        r = 20 + after * 120
        pygame.draw.ellipse(s, (235, 220, 170), (hx - r, hy - r * .22, r * 2, r * .44), 3)
        for i in range(12):
            a = math.pi + i * math.pi / 11
            s.fill((160, 130, 85), (int(hx + math.cos(a) * r * .8), int(hy + math.sin(a) * r * .55), 5, 5))


def tint(color, k):
    """Mix a colour toward white by k (0..1)."""
    return tuple(int(c + (255 - c) * k) for c in color)


def draw_twinkle(s, x, y, size, color):
    pygame.draw.line(s, color, (x - size, y), (x + size, y))
    pygame.draw.line(s, color, (x, y - size), (x, y + size))
    s.fill((255, 255, 255), (int(x) - 1, int(y) - 1, 3, 3))


def _draw_slash(s, kind, x, y, k, n, rarity=0):
    """Procedural pixel hit effect. k runs 0..1; n alternates the angle of stacked hits."""
    flip = -1 if n % 2 else 1
    lift = (0, 0, -10, 10)[n % 4]
    y += lift
    mark = RARITIES[rarity][1]                     # the weapon's rarity colours its mark
    core = tint(mark, .65)
    if rarity >= LEGENDARY:                        # top-tier weapons throw a halo of glints
        for i in range(8):
            a, d = i * math.tau / 8 + n + k * 2.5, 18 + 34 * k + (i % 3) * 6
            draw_twinkle(s, x + math.cos(a) * d, y + math.sin(a) * d * .8, max(1, int(6 * (1 - k))), core)
    if kind in ("Sword", "Axe"):
        wide = kind == "Axe"
        r, thick = (30, 13) if wide else (34, 4)
        a0, a1 = -2.3, -2.3 + 3.6 * min(1, k * 1.6)
        tail = a0 + 3.6 * max(0, k * 1.6 - .6)
        outer, inner = [], []
        for i in range(13):
            f = i / 12
            a = tail + (a1 - tail) * f
            cx, cy = math.cos(a), math.sin(a) * flip
            t = thick * math.sin(f * math.pi)
            outer.append((x + cx * r, y + cy * r))
            inner.append((x + cx * (r - t), y + cy * (r - t)))
        pygame.draw.polygon(s, mark, outer + inner[::-1])
        pygame.draw.lines(s, core, False, outer, 3 if wide else 2)
        if wide and k > .35:                       # chunks fly off a heavy hit
            for i in range(7):
                a, d = i * .9 + n, (k - .3) * 55
                s.fill(mark, (int(x + math.cos(a) * d), int(y + math.sin(a) * d), 5, 5))
    elif kind == "Spear":
        tip = x - 40 + 70 * min(1, k * 2)
        start = tip - 62 * (1 - max(0, k - .5))
        pygame.draw.line(s, mark, (start, y + 6 * flip), (tip, y), 4)
        pygame.draw.line(s, core, (start + 14, y + 4 * flip), (tip, y), 2)
        pygame.draw.polygon(s, mark, [(tip + 11, y), (tip - 3, y - 6), (tip - 3, y + 6)])
        pygame.draw.polygon(s, core, [(tip + 11, y), (tip - 3, y - 6), (tip - 3, y + 6)], 2)
    else:                                          # bare fist: a punch burst
        r = 7 + 22 * k
        for i in range(8):
            a = i * math.pi / 4 + n * .4
            pygame.draw.line(s, (255, 235, 150), (x + math.cos(a) * r * .45, y + math.sin(a) * r * .45),
                             (x + math.cos(a) * r, y + math.sin(a) * r), 3)
        if k < .5:
            pygame.draw.rect(s, (255, 255, 255), (x - 6, y - 6, 12, 12), border_radius=4)


def cast_under(s, cast, hx, hy, img):
    """Behind the hero: ground rings, glow and afterimages. Returns where the hero stands mid-cast."""
    i, age, targets = cast
    k = age / CAST_TIME
    color, lift = SHARD_COLORS[i], math.sin(math.pi * min(1, k * 1.25))
    for ring in range(3):                          # shockwaves spreading from the feet
        r = (k * 1.7 - ring * .22) * 90
        if 6 < r < 100:
            pygame.draw.ellipse(s, tint(color, ring * .25), (hx - r, hy - r * .22, r * 2, r * .44), 3)
    ghost = pygame.mask.from_surface(img).to_surface(setcolor=color, unsetcolor=(0, 0, 0, 0))
    x, y = hx, hy
    if i == 0:                                     # leaping strike toward the target
        reach = max(60, min(230, targets[0][0] - hx - 80))
        x, y = hx + lift * reach, hy - lift * 46
        for j in (3, 2, 1):
            back = math.sin(math.pi * min(1, max(0, k - j * .07) * 1.25))
            ghost.set_alpha(150 - j * 35)
            s.blit(ghost, ghost.get_rect(midbottom=(hx + back * reach, hy - back * 46)))
    else:                                          # rises into the air, charged with power
        y = hy - lift * (22 if i == 1 else 14)
    grow = 3 + int(math.sin(age * 28) > 0) * 2
    ghost.set_alpha(int(230 * (1 - k)))
    for dx, dy in ((grow, 0), (-grow, 0), (0, grow), (0, -grow)):
        s.blit(ghost, ghost.get_rect(midbottom=(x + dx, y + dy)))
    return x, y


def cast_over(s, cast, hx, hy):
    """In front: the shard flares overhead, then each power plays out in its own way."""
    i, age, targets = cast
    k = age / CAST_TIME
    color = SHARD_COLORS[i]
    gx, gy = hx, hy - 128
    if k < .65:
        for j in range(10):
            a, far = age * 5 + j * math.tau / 10, 16 + 20 * k + (j % 2) * 7
            pygame.draw.line(s, tint(color, .5), (gx + math.cos(a) * 12, gy + math.sin(a) * 12),
                             (gx + math.cos(a) * far, gy + math.sin(a) * far), 2)
        draw_shard(s, gx, gy, i, True, 9 + 8 * math.sin(math.pi * k / .65))
    if i == 0:                                     # a great leaf-green crescent and flying leaves
        for tx, ty in targets:
            if .18 < k < .75:
                sweep = min(1, (k - .18) / .22)
                for width, c in ((12, color), (5, tint(color, .75))):
                    pts = [(tx + math.cos(a) * 52, ty - 36 + math.sin(a) * 58) for a in
                           (-2.5 + 3.6 * sweep * n / 12 for n in range(13))]
                    pygame.draw.lines(s, c, False, pts, max(1, int(width * min(1, (.75 - k) * 4))))
            if k > .3:
                for j in range(14):
                    a, d = j * 2.4, (k - .3) * (80 + j % 4 * 22)
                    x, y = tx + math.cos(a) * d, ty - 36 + math.sin(a) * d * .7 + (k - .3) ** 2 * 70
                    pygame.draw.ellipse(s, tint(color, (j % 3) * .25), (x - 4, y - 2, 8, 4))
    elif i == 1:                                   # pillars of fire around the hero, then on every enemy
        spots = [(hx + d, hy, d // 40) for d in (-44, 44)] + [(tx, ty, n + 3) for n, (tx, ty) in enumerate(targets)]
        for x, y, n in spots:
            q = (k - .08 - max(0, n - 2) * .07) / .6
            if 0 < q < 1:
                tall = math.sin(math.pi * q) * 92
                for width, c in ((17, (200, 60, 30)), (11, color), (5, (255, 220, 110))):
                    top = tall * (1 - (17 - width) * .02)
                    left, right = [], []
                    for m in range(1, 6):
                        f = m / 6
                        w = width * (1 - f) ** .8
                        sw = math.sin(age * 22 + n * 2 + m * 1.7 + width) * (4 + 5 * f)
                        h = top * f * (.82 + .18 * math.sin(age * 17 + m * 2.3 + n))
                        left.append((x - w + sw, y - h))
                        right.insert(0, (x + w + sw, y - h))
                    tip = (x + math.sin(age * 25 + n) * 6, y - top * (1.05 + .12 * math.sin(age * 13 + n * 3)))
                    pygame.draw.polygon(s, c, [(x - width, y)] + left + [tip] + right + [(x + width, y)])
                for j in range(5):
                    rise = (q * 1.6 + j * .21) % 1
                    s.fill((255, 200, 80), (int(x - 15 + (j * 13) % 30), int(y - rise * (tall + 24)), 3, 4))
    else:                                          # facets fly in from all sides and lock together
        close = min(1, k / .55)
        for j in range(12):
            a = j * math.tau / 12 + (1 - close) * 2
            d = 58 + (1 - close) ** 2 * 150
            x, y = hx + math.cos(a) * d, hy - 55 + math.sin(a) * d * 1.1
            pygame.draw.polygon(s, tint(color, .35 if j % 2 else .75), [(x, y - 9), (x + 5, y), (x, y + 9), (x - 5, y)])
        if k > .5:
            beam = int((1 - k) * 44)
            s.fill(tint(color, .6), (int(hx) - beam // 2, 0, beam, max(0, int(hy) - 120)))
            for j in range(6):
                a = j * math.tau / 6 + age * 3
                draw_twinkle(s, hx + math.cos(a) * 72, hy - 55 + math.sin(a) * 76, int((1 - k) * 14), (225, 248, 255))


def draw_crystal(s, cx, cy, count, t):
    pts = [(cx + math.cos(i * math.pi / 3 + math.pi / 6) * 58, cy + math.sin(i * math.pi / 3 + math.pi / 6) * 66)
           for i in range(6)]
    veil = pygame.Surface((140, 156), pygame.SRCALPHA)
    local = [(x - cx + 70, y - cy + 78) for x, y in pts]
    for i in range(6):                             # translucent facets
        pygame.draw.polygon(veil, (200, 160, 255, 55 if i % 2 else 25), [(70, 78), local[i], local[(i + 1) % 6]])
    s.blit(veil, (cx - 70, cy - 78))
    pygame.draw.polygon(s, (185, 140, 255), pts, 3)
    for i, p in enumerate(pts):
        if (int(t * 6) + i) % 3 == 0:
            pygame.draw.line(s, (225, 248, 255), p, (cx + (p[0] - cx) * .7, cy + (p[1] - cy) * .7))
        pygame.draw.polygon(s, (205, 240, 255), [(p[0], p[1] - 6), (p[0] + 3, p[1]), (p[0], p[1] + 6), (p[0] - 3, p[1])])
    for i in range(count):                         # remaining attacks it can block
        x = cx - (count - 1) * 6 + i * 12
        pygame.draw.polygon(s, (230, 250, 255), [(x, cy + 70), (x + 4, cy + 75), (x, cy + 80), (x - 4, cy + 75)])




def title_backdrop():
    """Night sky with nebulae over the three realms (drawn once)."""
    if "title" not in _cache:
        s = pygame.Surface((W, H))
        for y in range(0, H, 3):
            k = y / H
            s.fill((int(12 + 38 * k), int(8 + 20 * k), int(30 + 62 * k)), (0, y, W, 3))
        rng = random.Random(7)
        for cx, cy, col in ((110, 90, (120, 50, 150)), (520, 60, (40, 90, 160)), (330, 200, (150, 60, 110))):
            cloud = pygame.Surface((W, H), pygame.SRCALPHA)
            for _ in range(70):
                x, y = rng.gauss(cx, 62), rng.gauss(cy, 24)
                pygame.draw.circle(cloud, (*col, 7), (int(x), int(y)), rng.randint(8, 30))
            s.blit(cloud, (0, 0))
        pygame.draw.circle(s, (74, 58, 120), (578, 108), 20)                  # ringed planet
        pygame.draw.circle(s, (104, 82, 150), (572, 102), 12)
        pygame.draw.ellipse(s, (190, 160, 225), (546, 100, 66, 17), 1)
        for x, h, c in ((40, 74, (30, 52, 58)), (170, 52, (36, 56, 70)), (270, 88, (82, 104, 150)),
                        (372, 70, (70, 90, 135)), (480, 56, (66, 40, 66)), (600, 82, (78, 36, 48))):
            peak = (x, 316 - h)
            pygame.draw.polygon(s, c, [(x - 112, 320), peak, (x + 112, 320)])
            if 240 < x < 420:                                                 # snow caps
                pygame.draw.polygon(s, (200, 218, 245), [(x - 22, peak[1] + 17), peak, (x + 22, peak[1] + 17),
                                                         (x + 8, peak[1] + 12), (x - 4, peak[1] + 19)])
        pygame.draw.polygon(s, (112, 40, 34), [(588, 235), (612, 235), (606, 244), (596, 241)])
        for col, pts in (((38, 84, 50), [(0, 292), (70, 304), (150, 300), (232, 322), (232, 360), (0, 360)]),
                         ((70, 40, 42), [(408, 322), (480, 302), (560, 306), (640, 290), (640, 360), (408, 360)]),
                         ((150, 175, 208), [(196, 360), (240, 318), (320, 308), (400, 318), (444, 360)])):
            pygame.draw.polygon(s, col, pts)
            pygame.draw.lines(s, shade(col, 38), False, pts[:-2], 2)
        for _ in range(22):
            pine(s, rng.randint(0, 218), rng.randint(310, 352), rng.randint(12, 24), (24, 62, 40))
        for _ in range(11):                                                   # lava cracks
            x, y = rng.randint(425, 630), rng.randint(320, 354)
            pygame.draw.lines(s, (255, 125, 40), False, [(x, y), (x + 8, y + 3), (x + 13, y - 1), (x + 21, y + 3)], 2)
        for _ in range(9):                                                    # ice spikes
            x, y = rng.randint(250, 390), rng.randint(324, 354)
            h = rng.randint(8, 18)
            pygame.draw.polygon(s, (190, 226, 255), [(x - 4, y), (x, y - h), (x + 4, y)])
            pygame.draw.line(s, (240, 250, 255), (x, y - h), (x, y - 2))
        _cache["title"] = s
    return _cache["title"]


def title_letters():
    """The big title, painted once, plus its blocks for the moving shine."""
    if "title_letters" not in _cache:
        surf, blocks = pygame.Surface((W, 200), pygame.SRCALPHA), []   # CROWN ends at y 190
        for word, top, px in (("THE TRIUNE", 66, 6), ("CROWN", 118, 10)):
            x = (W - (len(word) * 6 - 1) * px) // 2
            for ch in word:
                lit = [(c, row) for row, bits in enumerate(GLYPHS.get(ch, "").split())
                       for c, b in enumerate(bits) if b == "1"]
                for c, row in lit:
                    r = pygame.Rect(x + c * px, top + row * px, px, px)
                    pygame.draw.rect(surf, (24, 12, 30), r.inflate(4, 4).move(1, 2))
                for c, row in lit:
                    r = pygame.Rect(x + c * px, top + row * px, px, px)
                    col = (255, 236 - row * 18, 140 - row * 15)
                    pygame.draw.rect(surf, col, r)
                    surf.fill(shade(col, 34), (r.x, r.y, px, 2))
                    blocks.append((r.x + r.y * .6, r))
                x += 6 * px
        _cache["title_letters"] = (surf, blocks)
    return _cache["title_letters"]


def title_event(t, start, length=3.4, cycle=26.0):
    """A boss's little show: (strength 0..1, progress 0..1), repeating every cycle seconds."""
    k = ((t - start) % cycle) / length
    if k >= 1:
        return 0.0, 0.0
    return min(1.0, k * 5, (1 - k) * 3), k


def open_url(url):
    try:
        import platform
        platform.window.open(url, "_blank")             # in the browser build
    except Exception:
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass


def title_space(deco):
    """A light touch of the map's sky on the title: a few spiral galaxies, glowing stars and small planets around the edges."""
    rng = random.Random(14)
    for cx, cy, size, tilt, tone in ((46, 112, 13, .5, (190, 170, 255)), (596, 46, 11, 2.4, (255, 200, 170)),
                                     (236, 216, 9, 1.2, (160, 210, 255)), (614, 214, 8, .3, (255, 170, 220))):
        for i in range(56):
            a, d = i * .42, 1 + i * size / 56
            for arm in (0, math.pi):
                gx, gy = math.cos(a + arm) * d, math.sin(a + arm) * d * .42
                x, y = cx + gx * math.cos(tilt) - gy * math.sin(tilt), cy + gx * math.sin(tilt) + gy * math.cos(tilt)
                deco.set_at((int(x), int(y)), (*tuple(int(c * (.25 + .45 * (1 - i / 66))) for c in tone), 255))
        pygame.draw.circle(deco, (255, 245, 225, 255), (cx, cy), 1)
    for x, y, sz in ((20, 60, 2), (170, 20, 3), (110, 206, 2), (420, 214, 2), (520, 12, 3), (624, 118, 2), (330, 222, 3), (70, 176, 2)):
        col = rng.choice([(255, 255, 255), (200, 220, 255), (255, 230, 190)])
        deco.blit(soft_circle(sz * 2 + 2, col, 24), (x - sz * 2 - 2, y - sz * 2 - 2))
        deco.fill((*col, 255), (x, y, sz // 2 + 1, sz // 2 + 1))
        if sz >= 3:
            pygame.draw.line(deco, (*col, 255), (x - sz * 2, y), (x + sz * 2, y))
            pygame.draw.line(deco, (*col, 255), (x, y - sz * 2), (x, y + sz * 2))
    for x, y, r, tone, ring, banded in ((24, 196, 8, (150, 110, 200), True, True), (612, 168, 6, (214, 160, 96), False, True),
                                        (286, 214, 4, (120, 200, 190), False, False)):
        if ring:
            pygame.draw.arc(deco, (170, 140, 210, 255), (x - r * 2, y - r // 2, r * 4, r), 0, math.pi, 2)
        pygame.draw.circle(deco, (*shade(tone, -45), 255), (x, y), r)
        pygame.draw.circle(deco, (*tone, 255), (x - r // 5, y - r // 5), r * 4 // 5)
        if banded:
            for b in range(-r + 3, r - 2, max(3, r // 3)):
                half = int(math.sqrt(max(0, r * r - b * b)))
                pygame.draw.line(deco, (*shade(tone, -28 if (b // 3) % 2 else 18), 255), (x - half + 2, y + b), (x + half - 2, y + b))
        pygame.draw.circle(deco, (*shade(tone, 40), 255), (x - r // 3, y - r // 3), max(1, r // 3))
        pygame.draw.circle(deco, (*shade(tone, -70), 255), (x, y), r, 1)
        if ring:
            pygame.draw.arc(deco, (235, 210, 255, 255), (x - r * 2, y - r // 2, r * 4, r), math.pi, math.tau, 2)


def draw_title_scene(s, t, saved):
    bd = title_backdrop()
    s.blit(bd, (0, 0))
    thorn, thorn_k = title_event(t, 4)
    tyr, tyr_k = title_event(t, 12)
    queen_e, queen_k = title_event(t, 20)
    if thorn > .02:                                                           # trees ruffle and the ground shakes
        for y in range(262, 360, 3):
            off = int(math.sin(y * .45 + t * 36) * (1 + (356 - y) / 18) * thorn)
            if off:
                s.blit(bd, (off, y), (0, y, 236, 3))
    if tyr > .02:
        for y in range(300, 360, 3):
            off = int(math.sin(y * .7 + t * 40) * 1.6 * tyr)
            if off:
                s.blit(bd, (410 + off, y), (410, y, 230, 3))
    deco = _cache.get("title_deco")
    if deco is None:                                                          # faint nebulae and a distant moon, away from the title
        deco = _cache["title_deco"] = pygame.Surface((W, 230), pygame.SRCALPHA)
        for x, y, r, col, a in ((56, 44, 46, (120, 70, 190), 16), (96, 64, 30, (70, 100, 210), 14), (28, 150, 36, (200, 80, 150), 10),
                                (600, 160, 40, (60, 150, 180), 11), (560, 24, 28, (130, 80, 200), 12), (110, 30, 26, (90, 90, 220), 10)):
            deco.blit(soft_circle(r, col, a), (x - r, y - r))
        pygame.draw.circle(deco, (150, 146, 176, 230), (88, 156), 8)
        pygame.draw.circle(deco, (96, 92, 130, 255), (91, 158), 6)
        pygame.draw.circle(deco, (176, 172, 204, 255), (86, 153), 5)
        for cx_, cy_ in ((85, 158), (90, 152)):
            deco.set_at((cx_, cy_), (120, 116, 150, 255))
        for i in range(26):                                                   # a loose swirl of dust
            a = i * .5
            deco.set_at((int(604 + math.cos(a) * (2 + i * .5)), int(196 + math.sin(a) * (1 + i * .25))), (190, 170, 240, 120))
        title_space(deco)
    s.blit(deco, (0, 0))
    for i in range(250, 560):                                                 # more stars, leaving the area around the title alone
        h = (i * 2654435761) & 0xffffffff
        x, y = h % W, (h >> 12) % 228
        if 140 < x < 510 and y < 196:
            continue
        glint = math.sin(t * (1 + i % 3) + i * 1.7)
        if glint > -0.5:
            s.fill((235, 228, 255) if glint > .7 else (130, 122, 185), (x, y, 1, 1))
    for i in range(250):                                                      # twinkling stars
        glint = math.sin(t * (1 + i % 3) + i * 2.3)
        if glint > -0.4:
            x, y = (i * 97 + i * i * 13) % W, (i * 53) % 230
            s.fill((235, 228, 255) if glint > .6 else (150, 140, 200), (x, y, 1, 1))
            if glint > .93 and i % 4 == 0:
                s.fill((235, 228, 255), (x - 2, y, 5, 1))
                s.fill((235, 228, 255), (x, y - 2, 1, 5))
    k = (t % 6) / 0.9                                                         # shooting star
    if k < 1:
        x, y = 60 + 520 * ((int(t / 6) * 0.37) % 0.8) + k * 130, 14 + k * 50
        pygame.draw.line(s, (255, 245, 220), (x - 26, y - 10), (x, y), 1)
    for li, ch in enumerate("TURTLE"):                                        # a handful of stars that happen to line up
        for n, (gx, gy) in enumerate(TURTLE_STARS[ch]):
            h = (li * 37 + n * 11) * 2654435761 % 1000
            glint = math.sin(t * (1 + h % 3) + h)
            lum = 150 + int(70 * glint)
            x, y = 22 + li * 21 + gx * 5 + (h % 3) - 1, 14 + gy * 5 + (h // 3 % 3) - 1
            s.fill((lum, lum - 6, min(255, lum + 45)), (int(x), int(y), 1, 1))
            if glint > .9 and h % 2:
                s.fill((235, 228, 255), (int(x) - 1, int(y), 3, 1))
    ghost = boss_frame("title_ghost", monarch_image, t, 0, 0, 1, 0).subsurface((44, 10, 72, 62)).copy()   # peering over the planet
    ghost.set_alpha(34)
    ghost = pygame.transform.rotate(pygame.transform.scale(ghost, (40, 35)), 24)
    s.blit(ghost, ghost.get_rect(center=(563, 82)))
    pygame.draw.circle(s, (74, 58, 120), (578, 108), 20)
    pygame.draw.circle(s, (104, 82, 150), (572, 102), 12)
    pygame.draw.ellipse(s, (190, 160, 225), (546, 100, 66, 17), 1)
    # the two risen crown bearers, the queen, and the hero facing them (bare once their shard is taken)
    taken = saved.get("shards", []) if saved else []
    s.blit(boss_frame("title_thorn", thornlord_image, t, round(thorn, 1), 0, 3 if thorn > .15 and int(t * 8) % 2 == 0 else 1,
                      0 if 0 in taken else 1), (2, 206))
    s.blit(boss_frame("title_tyrant", tyrant_image, t, round(tyr, 1), 0, 1, 0 if 1 in taken else 1), (488, 208))
    if tyr > .02:                                                             # the ground bubbles and cracks, lava showing
        for i in range(11):
            x, y = 428 + i * 19, 330 + (i * 7) % 22
            for dx, dy in ((8, 3), (13, -1)):
                pygame.draw.line(s, (255, 200, 70), (x + dx - 8, y + dy - 3), (x + dx, y + dy), 1 + int(tyr * 2))
            k = (t * 1.2 + i * .37) % 1
            pygame.draw.circle(s, (255, 150, 50), (x + 6, int(y - k * 5)), int(1 + 3 * k * tyr), 1)
    queen = pygame.transform.scale(boss_frame("title_queen", queen_image, t, round(queen_e, 1), 0, 1, 0 if 2 in taken else 1), (114, 93))
    s.blit(queen, queen.get_rect(midbottom=(456, 346)))
    if thorn > .02:                                                           # thorny roots burst from the ground
        for i in range(9):
            x0, grow = 12 + i * 24, thorn * (26 + (i * 13) % 34)
            pts = [(x0 + math.sin(j * .6 + i) * 5, 350 - j * 4 - (i % 3) * 3) for j in range(int(grow / 4) + 1)]
            if len(pts) > 1:
                pygame.draw.lines(s, (44, 96, 46), False, pts, 3)
                pygame.draw.lines(s, (96, 150, 64), False, pts, 1)
                for j in range(1, len(pts), 2):
                    px, py = pts[j]
                    sd = 1 if j % 4 == 1 else -1
                    pygame.draw.polygon(s, (190, 170, 110), [(px, py), (px + sd * 5, py - 3), (px + sd * 1, py - 2)])
    if queen_e > .02:                                                         # ice spikes lengthen, a shield rises
        for i in range(9):
            x, y = 252 + i * 17, 340 + (i * 5) % 12
            h = (9 + (i * 7) % 9) * (1 + 1.6 * queen_e)
            pygame.draw.polygon(s, (190, 226, 255), [(x - 4, y), (x - 1, y - h), (x + 1, y - h * .6), (x + 4, y)])
            pygame.draw.line(s, (245, 252, 255), (x - 1, y - h), (x - 1, y - 2))
        gather = min(1, queen_k / .35)
        draw_ice_dome(s, 456, 348, gather, queen_k > .35, max(0.2, 1 - max(0, queen_k - .35) / .65 * .6), 56, 60)
    look = saved.get("look") if saved else None
    gear = saved.get("gear", {}) if saved else {}
    hero = hero_sprite(look or {k: 0 for k in LOOK_OPTIONS}, {k: gear.get(k) for k in SLOTS}, 3,
                       shock=max(thorn, tyr, queen_e) > .2)
    if 7 < t % 12 < 9.3:                                                      # now and then the hero glances away
        hero = pygame.transform.flip(hero, True, False)
    s.blit(hero, hero.get_rect(midbottom=(196, 348 + int(math.sin(t * 2.6) * 1.5))))
    for i in range(46):                                                       # leaves, snow and embers
        k = (t * (.12 + (i % 5) * .025) + i * .177) % 1
        if i % 3 == 0:
            s.fill((130, 205, 90), (int((i * 41) % 220 + math.sin(t * 2 + i) * 9), int(200 + k * 155), 3, 2))
        elif i % 3 == 1:
            s.fill((235, 245, 255), (int(230 + (i * 29) % 190 + math.sin(t + i) * 6), int(180 + k * 175), 2, 2))
        else:
            s.fill((255, 130 + int(110 * k), 45), (int(420 + (i * 37) % 215 + math.sin(t * 3 + i) * 5), int(352 - k * 160), 2, 2))
    # the crown, its three sockets empty, with the shards circling it
    cy = 32 + math.sin(t * 2) * 2
    orbit = [(math.cos(t * 1.1 + i * math.tau / 3), math.sin(t * 1.1 + i * math.tau / 3), i) for i in range(3)]
    for dx, dy, i in orbit:
        if dy < 0:
            draw_shard(s, 320 + dx * 62, cy + 3 + dy * 12, i, True, 6)
    crown = crown_image(3, (False, False, False))
    s.blit(crown, crown.get_rect(center=(320, int(cy) + 4)))
    for dx, dy, i in orbit:
        if dy >= 0:
            draw_shard(s, 320 + dx * 62, cy + 3 + dy * 12, i, True, 8)
    letters, bright = title_letters()
    s.blit(letters, (0, 0))
    shine = (t * 190) % 1100 - 150                                            # light sweeping the title
    for edge, r in bright:
        if abs(edge - shine) < 16:
            s.fill((255, 255, 235), r)
            s.fill(shade((255, 255, 235), 34), (r.x, r.y, r.w, 2))


def queen_image(t, wind, _slam, rage, frac, flash=False, die=0.0):
    """Layers: ice spires, orbiting shards, gown, bodice, arms and staff, hair, face, crown, jewel."""
    s = pygame.Surface((76, 62), pygame.SRCALPHA)
    ice, ice2, ice3, white = (150, 210, 250), (96, 150, 214), (60, 94, 160), (236, 248, 255)
    fz = min(1.0, die / .4)
    if die:                                                       # dying: the frost takes her, she sinks and the shards fall inward
        ice, ice2, ice3, white = (_mix(c, f, fz * .7) for c, f in zip((ice, ice2, ice3, white), ((225, 242, 255), (190, 220, 245), (150, 190, 230), (255, 255, 255))))
        wind = 0
    hy = round(math.sin(t * 1.8) * 2 - 3 * wind) + round(7 * min(1.0, die * 2))                  # she floats
    for x, h, w in ((10, 24, 6), (20, 36, 5), (56, 36, 5), (66, 24, 6), (4, 13, 4), (72, 13, 4)):
        pygame.draw.polygon(s, ice2, [(x - w, 61), (x, 61 - h), (x + w, 61)])
        pygame.draw.polygon(s, ice, [(x - w, 61), (x, 61 - h), (x - 1, 61)])
        pygame.draw.line(s, white, (x, 61 - h), (x, 61 - h + 7))
    orbit = [(math.cos(a) * 31 * (1 - .75 * min(1.0, die * 1.6)), math.sin(a) * 8 + 14 * min(1.0, die * 1.6), a, i) for i in range(6)
             for a in [t * (1.1 + 2.5 * wind + 6 * die) + i * math.tau / 6]]

    def shard(dx, dy, i):
        x, y = 38 + dx, 31 + dy + math.sin(t * 3 + i) * 2 - 9 * wind
        pygame.draw.polygon(s, ice, [(x, y - 5), (x + 2, y), (x, y + 5), (x - 2, y)])
        pygame.draw.line(s, white, (x, y - 4), (x, y + 1))
    for dx, dy, a, i in orbit:
        if math.sin(a) < 0:
            shard(dx, dy, i)
    hair = [(31, 14 + hy), (45, 14 + hy), (52, 30 + hy), (50 + math.sin(t * 2) * 2, 42 + hy), (44, 33 + hy),
            (32, 33 + hy), (26 + math.sin(t * 2 + 1) * 2, 42 + hy), (24, 30 + hy)]
    pygame.draw.polygon(s, (190, 225, 255), hair)
    gown = [(33, 31 + hy), (43, 31 + hy), (52, 44 + hy), (58, 56 + hy), (52, 53 + hy), (48, 60 + hy),
            (43, 54 + hy), (38, 61 + hy), (33, 54 + hy), (28, 60 + hy), (24, 53 + hy), (18, 56 + hy), (24, 44 + hy)]
    pygame.draw.polygon(s, ice2, gown)
    pygame.draw.polygon(s, ice, [(33, 31 + hy), (38, 31 + hy), (36, 55 + hy), (28, 54 + hy), (25, 46 + hy)])
    pygame.draw.polygon(s, white, [(36, 34 + hy), (40, 34 + hy), (43, 50 + hy), (38, 56 + hy), (33, 50 + hy)])
    for x, y in ((30, 46), (46, 44), (50, 52), (27, 51), (38, 43)):
        s.fill(white if int(t * 4 + x) % 3 else (255, 255, 255), (x, y + hy, 1, 2))
    pygame.draw.polygon(s, ice3, [(32, 24 + hy), (44, 24 + hy), (42, 33 + hy), (34, 33 + hy)])
    for side in (-1, 1):                                          # collar spikes
        pygame.draw.polygon(s, white, [(38 + side * 6, 26 + hy), (38 + side * 15, 17 + hy), (38 + side * 9, 29 + hy)])
    for side in (-1, 1):                                          # arms lift to cast
        hand = (38 + side * (17 - 2 * wind), 37 + hy - 22 * wind)
        pygame.draw.line(s, ice, (38 + side * 7, 27 + hy), hand, 3)
        pygame.draw.circle(s, (206, 222, 250), (int(hand[0]), int(hand[1])), 2)
        if side < 0:                                              # staff
            top = (hand[0] - 1, hand[1] - 20)
            pygame.draw.line(s, (200, 214, 235), (hand[0] + 1, hand[1] + 17), top, 2)
            pygame.draw.polygon(s, (90, 200, 255), [(top[0], top[1] - 7), (top[0] + 4, top[1]),
                                                    (top[0], top[1] + 3), (top[0] - 4, top[1])])
            s.fill(white, (int(top[0]) - 1, int(top[1]) - 4, 2, 3))
        elif wind > .2:
            pygame.draw.circle(s, white, (int(hand[0]), int(hand[1]) - 3), int(2 + 3 * wind))
    pygame.draw.ellipse(s, (214, 230, 252), (32, 13 + hy, 13, 14))       # face
    eye = (255, 255, 255) if rage >= 3 or wind else (60, 130, 230)
    if die:                                                       # eyes close and go pale
        eye = _mix((60, 130, 230), (190, 205, 232), die / .25)
    for x in (34, 40):
        pygame.draw.line(s, (80, 110, 170), (x, 17 + hy), (x + 2, 18 + hy if x < 38 else 16 + hy))
        s.fill(eye, (x, 19 + hy, 2, 2))
    pygame.draw.line(s, (96, 110, 180), (36, 23 + hy), (40, 23 + hy))
    pygame.draw.polygon(s, (170, 195, 235), [(30, 15 + hy), (30, 7 + hy), (33, 11 + hy), (34, 3 + hy), (37, 9 + hy),
                                             (38, hy), (40, 9 + hy), (43, 3 + hy), (44, 11 + hy), (47, 7 + hy), (47, 15 + hy)])
    pygame.draw.line(s, white, (31, 14 + hy), (46, 14 + hy))
    if frac > 0:
        draw_shard(s, 38, 10 + hy, 2, True, 6)
    for dx, dy, a, i in orbit:
        if math.sin(a) >= 0:
            shard(dx, dy, i)
    for sx, sy, n in ((30, 38, 5), (47, 40, 4), (36, 20, 3), (22, 56, 3), (53, 52, 3)):         # fixed glints on gown and hair
        for j in range(n):
            if 0 <= sx + j < 76 and 0 <= sy + hy - j < 62 and s.get_at((sx + j, sy + hy - j))[3]:
                s.set_at((sx + j, sy + hy - j), (255, 255, 255))
    band = (t * 26) % 150 - 40                                                                   # a slow sheen crossing the gown
    for off, k in ((0, .55), (5, .3)):
        for x in range(76):
            y = int(band + off) - x
            if 0 <= y < 62 and s.get_at((x, y))[3] and not (30 <= x <= 46 and 12 <= y <= 28):
                c = s.get_at((x, y))
                s.set_at((x, y), tuple(int(c[j] + (255 - c[j]) * k) for j in range(3)) + (c[3],))
    return finish_boss(s, None, (38, 10 + hy), 2, frac, t, flash)


def draw_ice_dome(s, x, y, gather, solid, left, rx=68, ry=70):
    """Crystals spiral inward (gather 0..1) and lock into a faceted dome that thins as it expires (left 1..0)."""
    t = pygame.time.get_ticks() / 1000
    cx, cy = x, y - ry + 16
    if solid:
        veil = pygame.Surface((rx * 2 + 2, ry * 2 + 2), pygame.SRCALPHA)
        pts = [(rx + math.cos(i * math.pi / 5 + math.pi / 10) * rx, ry + math.sin(i * math.pi / 5 + math.pi / 10) * ry)
               for i in range(10)]
        for i in range(10):
            a = 40 + (i % 3) * 22 + (50 if int(t * 7) % 10 == i else 0)
            pygame.draw.polygon(veil, (170, 220, 255, int(a * (.4 + .6 * left))), [(rx, ry * .7), pts[i], pts[i - 1]])
        pygame.draw.polygon(veil, (225, 246, 255, int(120 + 135 * left)), pts, 3)
        s.blit(veil, (cx - rx, cy - ry))
    for i in range(18):
        k = 1 if solid else max(0, min(1, gather * 1.6 - (i % 6) * .1))
        a = i * math.tau / 18 + (t * .5 if solid else (1 - k) * 5 + t * 2)
        d = 1 + (1 - k) * 1.5
        px, py = cx + math.cos(a) * rx * d, cy + math.sin(a) * ry * d
        h = 5 + i % 3 * 2
        pygame.draw.polygon(s, (205, 238, 255), [(px, py - h), (px + 3, py), (px, py + h), (px - 3, py)])
        pygame.draw.line(s, (255, 255, 255), (px, py - h + 1), (px, py))


def monarch_image(t, wind, slam, rage, frac, flash=False, opts=None):
    """Layers: halo, starry cape, draped robe with its tiny cosmos, orb, mantle collar, gauntlets, hood with floating eyes, crown."""
    s = pygame.Surface((76, 62), pygame.SRCALPHA)
    d = pygame.draw
    o = opts or {}          # scene options: hands, gems (sockets filled), crown, mouth (0..1)
    void, robe, robe2, deep, trim = (22, 12, 40), (62, 36, 98), (96, 58, 140), (40, 22, 66), (226, 186, 82)
    hy = round(math.sin(t * 1.5) * 2 - 2 * wind)
    d.ellipse(s, (150, 110, 220), pygame.Rect(12, 2 + hy, 52, 30), 2)
    for i in range(10):
        a = t * (.8 + 3 * wind) + i * math.tau / 10
        s.fill((255, 240, 190), (int(38 + math.cos(a) * 26), int(17 + hy + math.sin(a) * 15), 2, 2))
    cape = [(24, 26 + hy), (52, 26 + hy), (68, 56 + math.sin(t * 2) * 3), (58, 52), (52, 60), (44, 54), (38, 61),
            (32, 54), (24, 60), (18, 52), (8, 56 + math.sin(t * 2 + 2) * 3)]
    d.polygon(s, void, cape)
    for i in range(24):                                          # stars inside the cape
        x, y = 18 + (i * 17) % 40, 32 + (i * 11) % 22
        if int(t * 3 + i) % 4:
            s.fill((200, 180, 255) if i % 3 else (255, 255, 255), (x, y, 1, 1))
    d.lines(s, robe2, False, cape[1:], 2)
    body = [(27, 34 + hy), (49, 34 + hy), (55, 54), (49, 60), (43, 55), (38, 61), (33, 55), (27, 60), (21, 54)]
    d.polygon(s, robe, body)
    d.polygon(s, deep, [(27, 34 + hy), (33, 34 + hy), (31, 55), (27, 60), (21, 54)])        # shaded left side
    for x in (30, 34, 42, 46):                                                              # draping folds
        d.line(s, deep, (x, 40 + hy), (x + (x - 38) // 3, 57))
    d.line(s, robe2, (49, 34 + hy), (55, 54))
    d.lines(s, robe2, False, [(21, 54), (27, 60), (33, 55), (38, 61), (43, 55), (49, 60), (55, 54)])
    for i in range(14):                                          # stars flow down the robe
        x, y = 24 + (i * 7) % 28, 38 + (i * 5) % 20
        if int(t * 2 + i) % 3 and 22 + max(0, y - 54) < x < 54 - max(0, y - 54):
            s.fill((220, 200, 255), (x, y, 1, 1))
    s.fill((150, 205, 255), (29, 50, 2, 2))                      # a ringed planet,
    s.fill((255, 225, 150), (28, 51, 4, 1))
    s.fill((255, 222, 90), (45, 40, 2, 2))                       # a sun,
    s.set_at((44, 41), (255, 140, 50))
    s.set_at((47, 40), (255, 140, 50))
    s.fill((190, 130, 255), (43, 49, 3, 3))                      # and a black hole
    s.set_at((44, 50), void)
    core = int(4 + 2 * math.sin(t * 5) + 3 * wind)
    d.circle(s, (120, 70, 190), (38, 45), core + 2, 1)
    d.circle(s, (190, 130, 255), (38, 45), core)
    d.circle(s, void, (38, 45), max(1, core - 2))
    s.set_at((38, 45), (240, 210, 255))
    collar = [(17, 29 + hy), (30, 24 + hy), (46, 24 + hy), (59, 29 + hy), (55, 36 + hy), (38, 39 + hy), (21, 36 + hy)]
    d.polygon(s, robe2, collar)
    d.polygon(s, deep, [(21, 36 + hy), (38, 39 + hy), (55, 36 + hy), (52, 33 + hy), (38, 36 + hy), (24, 33 + hy)])
    d.line(s, (130, 84, 176), (30, 25 + hy), (46, 25 + hy))
    d.lines(s, trim, False, [(17, 29 + hy), (21, 36 + hy), (38, 39 + hy), (55, 36 + hy), (59, 29 + hy)])
    d.polygon(s, trim, [(38, 31 + hy), (41, 35 + hy), (38, 39 + hy), (35, 35 + hy)])         # gold clasp
    s.set_at((37, 34 + hy), (255, 246, 190))
    s.set_at((38, 36 + hy), (190, 130, 255))
    for side in (-1, 1) if o.get("hands", True) else ():          # floating gauntlets
        gx = 38 + side * (28 - 6 * wind) - 8 * slam
        gy = 40 + math.sin(t * 2.3 + side) * 3 - 14 * wind + 6 * slam
        d.circle(s, robe2, (int(gx), int(gy)), 5)
        for dd in (-4, 0, 4):
            d.line(s, trim, (gx + dd * .6, gy + 3), (gx + dd, gy + 8), 2)
        d.circle(s, (240, 210, 255), (int(gx), int(gy)), 1 + int(2 * wind))
    hood = [(27, 27 + hy), (29, 13 + hy), (34, 8 + hy), (43, 8 + hy), (47, 13 + hy), (49, 27 + hy), (43, 25 + hy), (38, 28 + hy), (33, 25 + hy)]
    d.polygon(s, robe, hood)
    d.polygon(s, deep, [(27, 27 + hy), (29, 13 + hy), (32, 10 + hy), (32, 22 + hy), (33, 25 + hy)])
    d.lines(s, robe2, False, [(34, 8 + hy), (43, 8 + hy), (47, 13 + hy), (49, 27 + hy)])
    d.polygon(s, void, [(32, 15 + hy), (44, 15 + hy), (43, 24 + hy), (38, 27 + hy), (33, 24 + hy)])
    eye = (255, 90, 120) if rage >= 3 else (214, 136, 255)
    for side in (-1, 1):                                         # two beady eyes floating in the dark
        x, y = 38 + side * 4, 19 + hy + round(math.sin(t * 3 + side))
        s.fill((74, 38, 112), (x - 2, y - 1, 4, 4))
        s.fill(eye, (x - 1, y, 2, 2 + int(wind)))
    if o.get("mouth", 0) > 0:                                    # a cry of despair
        d.ellipse(s, (150, 70, 170), (35, 21 + hy, 6, int(2 + 5 * o["mouth"])), 1)
    gems = [((33, 13 + hy), 0), ((38, 13 + hy), 1), ((43, 13 + hy), 2)]
    if o.get("crown", frac > 0):                                 # only the Triune Crown sits on his head, bobbing with it
        s.blit(crown_pixels(o.get("gems", (True, True, True))), (28, 3 + hy))
    return finish_boss(s, None, None, 0, frac, t, flash, gems if o.get("crown", frac > 0) else [])


GUARD_COLORS = {"thorn": ((62, 108, 52), (110, 160, 70), (255, 220, 80)),
                "ember": ((112, 52, 44), (170, 80, 50), (255, 170, 40)),
                "frost": ((78, 112, 170), (150, 196, 240), (235, 250, 255))}


def guard_image(theme, t, wind, slam, rage, frac, flash=False):
    """The Monarch's armoured guards: one body, a themed helm and weapon for each domain."""
    s = pygame.Surface((40, 42), pygame.SRCALPHA)
    dark, light, glow = GUARD_COLORS[theme]
    bob = round(math.sin(t * 2.4 + len(theme)))
    for x in (13, 22):                                          # legs: lit edge, shaded plate, boots
        pygame.draw.rect(s, dark, (x, 30, 6, 11))
        pygame.draw.line(s, dim(light, .8), (x, 31), (x, 37))
        pygame.draw.line(s, dim(dark, .6), (x + 5, 31), (x + 5, 40))
        pygame.draw.rect(s, light, (x - 1, 38, 8, 3))
        pygame.draw.line(s, dim(light, .7), (x - 1, 40), (x + 6, 40))
    pygame.draw.polygon(s, dark, [(10, 17 + bob), (30, 17 + bob), (27, 31), (13, 31)])
    pygame.draw.polygon(s, light, [(15, 19 + bob), (25, 19 + bob), (23, 28), (17, 28)])
    pygame.draw.polygon(s, dim(light, .72), [(20, 19 + bob), (25, 19 + bob), (23, 28), (20, 28)])   # shaded right half
    pygame.draw.line(s, tint(light, .55), (15, 19 + bob), (17, 27))
    pygame.draw.rect(s, dim(dark, .55), (13, 29, 14, 2))                                         # belt
    s.set_at((20, 29), glow)
    pulse = (math.sin(t * 3.2 + len(theme)) + 1) / 2                                             # shard power in the chest
    halo = pygame.Surface((14, 14), pygame.SRCALPHA)
    for r, a_ in ((6, 40), (4, 70)):
        pygame.draw.circle(halo, (*glow, int(a_ * (.5 + .5 * pulse))), (7, 7), r)
    s.blit(halo, (13, 17 + bob))
    pygame.draw.circle(s, dim(dark, .45), (20, 24 + bob), 3)
    pygame.draw.circle(s, glow, (20, 24 + bob), 2 if pulse < .5 else 3)
    s.set_at((20, 24 + bob), tint(glow, .45 + .5 * pulse))
    for x in (9, 31):                                           # pauldrons with a dark underside
        pygame.draw.circle(s, dim(light, .68), (x, 20 + bob), 4)
        pygame.draw.circle(s, light, (x - 1, 19 + bob), 3)
        s.set_at((x - 2, 17 + bob), tint(light, .6))
    pygame.draw.rect(s, dim(light, .72), (13, 7 + bob, 14, 11), border_radius=3)                 # helm
    pygame.draw.rect(s, light, (13, 7 + bob, 12, 10), border_radius=3)
    pygame.draw.line(s, tint(light, .55), (15, 7 + bob), (22, 7 + bob))
    pygame.draw.rect(s, (24, 16, 30), (15, 11 + bob, 10, 3))
    for x in (16, 22):
        s.fill(glow, (x, 12 + bob, 2, 2))
    lift = round(9 * wind - 12 * slam)
    hand = (34, 26 + bob - lift)
    pygame.draw.line(s, dark, (31, 20 + bob), hand, 4)
    if theme == "thorn":
        for side in (-1, 1):
            _vine(s, _curve((20 + side * 6, 8 + bob), (20 + side * 15, 8 + bob), (20 + side * 14, 1 + bob), 5), 3, dark, light)
        pygame.draw.line(s, (92, 62, 40), (hand[0], hand[1] + 7), (hand[0] + 1, hand[1] - 9), 2)
        pygame.draw.circle(s, light, (hand[0] + 1, hand[1] - 10), 4)
        for d in ((-6, 0), (4, -4), (3, 4), (-3, -6)):
            pygame.draw.line(s, (225, 210, 160), (hand[0] + 1, hand[1] - 10), (hand[0] + 1 + d[0], hand[1] - 10 + d[1]))
        pygame.draw.circle(s, dark, (6, 27 + bob), 6)
    elif theme == "ember":
        for side in (-1, 1):
            pygame.draw.polygon(s, (230, 205, 170), [(20 + side * 6, 8 + bob), (20 + side * 13, 6 + bob),
                                                     (20 + side * 12, bob), (20 + side * 8, 5 + bob)])
        pygame.draw.polygon(s, glow, [(16, 15 + bob), (24, 15 + bob), (22, 17 + bob + round(3 * slam)), (18, 17 + bob)])
        pygame.draw.polygon(s, (255, 120, 30), [(hand[0] - 3, hand[1]), (hand[0] + 1, hand[1] - 11 - int(t * 9) % 3),
                                                (hand[0] + 4, hand[1] - 3)])
        pygame.draw.line(s, glow, (hand[0] + 1, hand[1] - 7), (hand[0] + 1, hand[1] + 1), 2)
    else:
        for x, h in ((14, 5), (20, 7), (26, 5)):
            pygame.draw.polygon(s, glow, [(x - 2, 8 + bob), (x, 8 + bob - h), (x + 2, 8 + bob)])
        pygame.draw.line(s, (200, 214, 235), (hand[0] + 1, hand[1] + 9), (hand[0] + 1, hand[1] - 11), 2)
        pygame.draw.polygon(s, glow, [(hand[0] + 1, hand[1] - 16), (hand[0] + 4, hand[1] - 10), (hand[0] - 2, hand[1] - 10)])
        pygame.draw.polygon(s, light, [(1, 21 + bob), (12, 21 + bob), (11, 31 + bob), (6, 36 + bob), (2, 31 + bob)])
        pygame.draw.line(s, glow, (6, 23 + bob), (6, 33 + bob))
    return finish_boss(s, None, None, 0, 0, t, flash)


def draw_beam(s, hx, hy, bx, by, k, hit, after):
    """Charge: an orb swells and a sight line finds the hero. Then the beam lands."""
    t = pygame.time.get_ticks() / 1000
    ox, oy = bx - 34, by - 56
    tx, ty = hx, hy - 52
    if hit <= 0:
        r = 3 + 17 * k
        for i in range(22):
            a, d = i * 2.4, (1 - (t * 1.4 + i * .13) % 1) * (30 + 40 * k)
            s.fill((205, 160, 255), (int(ox + math.cos(a) * d), int(oy + math.sin(a) * d), 3, 3))
        pygame.draw.circle(s, (130, 60, 210), (ox, oy), int(r))
        pygame.draw.circle(s, (255, 240, 255), (ox, oy), int(r * .5))
        ta = math.atan2(ty - oy, tx - ox) % math.tau
        ease = min(1, k * 1.1) ** 2
        for j in range(11):
            a0 = 1.5 * math.pi + (j - 5) * .24 + math.sin(t * 3 + j) * .05
            a = a0 + (ta - a0) * ease + (j - 5) * .01 * (1 - ease)
            if j % 2 == 0 or int(t * 14 + j) % 3:
                col = (255, 90, 130) if j % 3 == 0 else (205, 160, 255)
                pygame.draw.line(s, col, (ox, oy), (ox + math.cos(a) * 420, oy + math.sin(a) * 420), 1)
    elif after < .6:
        reach = min(1, hit * 2.5)
        end = (ox + (tx - ox) * reach, oy + (ty - oy) * reach)
        shrink = 1 - after / .6
        for width, col in ((38, (90, 40, 160)), (26, (170, 90, 240)), (14, (235, 200, 255)), (6, (255, 255, 255))):
            w = max(1, int((width + math.sin(t * 60) * 3) * shrink))
            pygame.draw.line(s, col, (ox, oy), end, w)
            pygame.draw.circle(s, col, (int(end[0]), int(end[1])), w // 2 + int(6 * reach))


def draw_black_hole(s, x, y, gather, solid, left):
    """The sky darkens and a spiralling hole wraps the Monarch."""
    t = pygame.time.get_ticks() / 1000
    strength = min(1, gather) * (min(1, left * 5) if solid else 1)
    shadow = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    shadow.fill((4, 0, 14, int(150 * strength)))
    pygame.draw.circle(shadow, (0, 0, 0, 0), (int(x), int(y - 56)), int(74 * strength))
    s.blit(shadow, (0, 0))
    cx, cy = x, y - 56
    for arm in range(5):
        pts = []
        for i in range(14):
            a = arm * math.tau / 5 + i * .32 - t * 4
            d = (14 + i * 5.2) * strength
            pts.append((cx + math.cos(a) * d, cy + math.sin(a) * d * .8))
        pygame.draw.lines(s, (150, 90, 230), False, pts, 2)
    for i in range(40):
        p = (t * .9 + i * .137) % 1
        a = i * 2.4 + p * 5 - t * 2
        d = (1 - p) * 115 * strength
        s.fill((230, 205, 255), (int(cx + math.cos(a) * d), int(cy + math.sin(a) * d * .8), 2, 2))
    if solid:
        pygame.draw.circle(s, (205, 160, 255), (int(cx), int(cy)), int(64 + math.sin(t * 9) * 3), 2)


BOSS_ART = {"thornlord": (thornlord_image, draw_root_attack), "tyrant": (tyrant_image, None),
            "queen": (queen_image, None), "monarch": (monarch_image, draw_beam)}
for _theme in GUARD_COLORS:
    BOSS_ART["guard_" + _theme] = (lambda *a, th=_theme: guard_image(th, *a), None)
    BOSS_ART["warden_" + _theme] = (lambda *a, th=_theme: pygame.transform.scale(guard_image(th, *a), (120, 126)), None)


def head_shot(kind, t, dead=False):
    """A boss's head and shoulders for the dialogue portrait (dead: the shriveled, drained or frozen state after the fight)."""
    fn = {"Thorn Lord": thornlord_image, "Ember Tyrant": tyrant_image,
          "Frost Queen": queen_image, "Hollow Monarch": monarch_image}[kind]
    if dead and kind != "Hollow Monarch":
        img = boss_frame("deadface_" + kind, lambda *a, f=fn: f(*a, 1.0), t, 0, 0, 1, 0)
    else:
        img = boss_frame("face_" + kind, fn, t, 0, 0, 1, 0)       # the jewels are no longer theirs
    box_ = img.get_bounding_rect()
    area = pygame.Rect(0, 0, 76, 74)
    area.midtop = (img.get_width() // 2, max(0, box_.y - 2) if kind != "Ember Tyrant" else 6)
    if kind == "Ember Tyrant":
        area.centerx = img.get_width() // 2 - 2
    return img, area.clip(img.get_rect())


def draw_portrait(s, r, speaker, t, hero, dead=False):
    if speaker == "Narrator":                      # an open book under drifting sparks
        cx, cy = r.centerx, r.centery + 8
        poly(s, (120, 70, 50), [(cx - 38, cy - 12), (cx, cy - 4), (cx + 38, cy - 12), (cx + 38, cy + 20), (cx, cy + 28), (cx - 38, cy + 20)])
        for side in (-1, 1):
            poly(s, (240, 228, 196), [(cx, cy - 6), (cx + side * 34, cy - 18), (cx + side * 34, cy + 14), (cx, cy + 23)])
            for j in range(4):
                pygame.draw.line(s, (150, 125, 100), (cx + side * 6, cy + j * 6 - 2), (cx + side * 29, cy + j * 6 - 11))
        for i in range(7):
            k = (t * .4 + i / 7) % 1
            draw_twinkle(s, cx + math.sin(i * 2.3 + t) * 30, cy - 14 - k * 28, 2 if k < .6 else 1, (255, 235, 150))
    elif speaker == "You":
        img = hero_sprite(hero.look, hero.gear, 6)
        s.set_clip(r)
        s.blit(img, img.get_rect(midtop=(r.centerx, r.y - img.get_bounding_rect().y + 4)))
        s.set_clip(None)
    else:
        img, area = head_shot(speaker, t, dead)
        s.blit(img, area.move(r.centerx - area.w // 2 - area.x, r.centery - area.h // 2 - area.y), area)


def scene_bg(s, region, t):
    bg = _cache.get(("scene", region))
    if bg is None:
        bg = _cache["scene", region] = pygame.transform.scale(backdrop(region), (768, 240))
    s.fill((10, 6, 22))
    s.blit(bg, (int(-64 + math.sin(t * .25) * 50), 0))


def soft_circle(r, col, a):
    key = ("soft", r, col, a // 16)
    if key not in _sprites:
        c = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        pygame.draw.circle(c, (*col, a), (r, r), r)
        _sprites[key] = c
    return _sprites[key]


def draw_vapor(s, cx, cy, spread, t, amount, rise=50):
    """Three layers of purple smoke: dark, mid and pale wisps that swirl and rise."""
    layers = ((( 60, 28, 100), 12, .35), ((120, 70, 180), 9, .55), ((195, 150, 245), 6, .8))
    for li, (col, size, speed) in enumerate(layers):
        for i in range(int(34 * amount)):
            k = (t * speed * .5 + i * .6180339 + li * .31) % 1
            a = i * 2.399 + li + math.sin(t * .8 + i) * .6
            x = cx + math.cos(a) * spread * (.25 + .75 * ((i * 7 + li) % 10) / 10) + math.sin(t * 1.3 + i * 1.7) * 6 * k
            y = cy + math.sin(a) * spread * .5 - k * rise
            r = max(2, int(size * (.5 + k)))
            s.blit(soft_circle(r, col, int(150 * (1 - k) * (1 - .15 * li)) + 10), (int(x) - r, int(y) - r))


BOSS_DEATH = {"thornlord": 2.0, "tyrant": 2.0, "queen": 1.8, "monarch": 2.0}     # seconds each boss takes to go


def _tinted(img, mult, add=(0, 0, 0)):
    o = img.copy()
    o.fill((*mult, 255), special_flags=pygame.BLEND_RGBA_MULT)
    if any(add):
        o.fill((*add, 0), special_flags=pygame.BLEND_RGB_ADD)
    return o


def draw_boss_death(s, art, img, x, y, u, t, rage=1):
    """Each crown boss goes its own way, redrawn live from its own model: the Thorn Lord wilts, his eyes die and vines and leaves fall away;
    the Tyrant's fire drains out and the cooled stone crumbles to ash; the Queen freezes, cracks and shatters; the Monarch
    swells with light and vaporizes from the middle out. u runs 0..1."""
    fn = {"thornlord": thornlord_image, "tyrant": tyrant_image, "queen": queen_image}.get(art)
    rd = pygame.draw
    if fn:
        img = fn(int(t * 12) / 12, 0, 0, rage, 0, False, u)
    else:
        img = monarch_image(int(t * 12) / 12, min(1.0, u * 2.2), 0, 1, 0, False, {"hands": u < .3, "crown": False})
    w, h = img.get_size()
    left, top = int(x - w / 2), int(y - h)
    if art == "thornlord":
        k = max(0.0, (u - .55) / .45)                                          # the husk sinks and fades at the end
        pic = pygame.transform.scale(img, (w, max(4, int(h * (1 - .25 * k)))))
        pic.set_alpha(int(255 * (1 - k)))
        s.blit(pic, pic.get_rect(midbottom=(x, y)))
        for i in range(10):                                                    # vines snap loose and tumble
            k2 = (u - .08 - i * .035) / .5
            if 0 < k2 < 1:
                side = 1 if i % 2 else -1
                vx = x + side * (w * .3 + (i % 3) * 7) + side * k2 * 10
                vy = y - h * .6 + k2 * k2 * h * .7
                a = k2 * 5 * side + i
                dx, dy = math.cos(a) * 6, math.sin(a) * 6
                rd.line(s, (58, 50, 34), (vx - dx, vy - dy), (vx + dx, vy + dy), 3)
                rd.line(s, (122, 106, 58), (vx - dx, vy - dy), (vx + dx, vy + dy), 1)
        for i in range(30):                                                    # leaves let go and spiral down
            k2 = u * 1.5 - ((i * 37) % 10) * .06
            if 0 < k2 < 1:
                lx = x + (((i * 53) % 100) - 50) / 100 * w * .75 + math.sin(k2 * 7 + i) * 12
                ly = y - h * (.95 - ((i * 31) % 60) / 100) + k2 * h * .9
                col = ((110, 170, 76), (190, 160, 60), (130, 88, 42))[i % 3] if u < .5 else ((170, 140, 60), (130, 88, 42), (96, 70, 40))[i % 3]
                rd.polygon(s, col, [(lx, ly - 3), (lx + 3, ly), (lx, ly + 3), (lx - 3, ly)])
        if u > .75:                                                            # a last puff of spores
            for i in range(14):
                a = i * 2.4
                r_ = (u - .75) * 120
                s.fill((150, 120, 60) if i % 2 else (110, 90, 50), (int(x + math.cos(a) * r_ * (.4 + (i % 4) * .2)), int(y - h * .3 - math.sin(a) * r_ * .5 - (u - .75) * 40), 2, 2))
    elif art == "tyrant":
        flare = max(0.0, 1 - u / .12)
        if flare:
            glow = pygame.Surface((w, h), pygame.SRCALPHA)
            rd.ellipse(glow, (255, 200, 90, int(120 * flare)), (0, h * .15, w, h * .8))
            s.blit(glow, (left, top))
        sw = 6
        for i in range(0, w, sw):                                              # the cooled stone breaks up and sifts away
            loc = max(0.0, (u - .5 - ((i // sw * 7) % 11) / 11 * .22) / .38)
            if loc >= 1:
                continue
            strip = img.subsurface((i, 0, min(sw, w - i), h)).copy()
            strip.set_alpha(int(255 * (1 - loc)))
            s.blit(strip, (left + i, top + int(loc * loc * h * .3)))
        for i in range(40):
            k2 = (u * 1.5 + i * .027) % 1
            if u > .05:
                ex = x + (((i * 47) % 100) - 50) / 100 * w * .6 + math.sin(k2 * 5 + i) * 6
                ey = y - h * .25 - k2 * h * .85
                if i % 3 and u < .55:
                    s.fill((255, int(190 - 120 * k2), 40), (int(ex), int(ey), 2, 2))
                elif u > .45:
                    g = 90 + (i * 13) % 50
                    s.fill((g, g - 4, g + 4), (int(ex), int(ey), 3 if i % 2 else 2, 2))
    elif art == "queen":
        if u < .5:
            sh = int(math.sin(u * 90) * 1.5 * min(1.0, u / .3))
            s.blit(img, (left + sh, top))
            cr = min(1.0, max(0.0, (u - .25) / .25))                           # cracks run across the frozen body
            for i, (ax, ay, bx, by) in enumerate(((.5, .3, .25, .1), (.5, .3, .8, .2), (.5, .3, .4, .7), (.5, .3, .72, .8), (.45, .55, .15, .6), (.55, .5, .9, .55))):
                pts = [(left + w * (ax + (bx - ax) * cr * f / 4 + ((i * f * 7) % 3 - 1) * .02), top + h * (ay + (by - ay) * cr * f / 4)) for f in range(5)]
                if cr > 0:
                    rd.lines(s, (40, 70, 140), False, pts, 3)
                    rd.lines(s, (255, 255, 255), False, pts, 1)
        else:
            v = (u - .5) / .5
            if v < .08:
                fl = pygame.Surface((w, h), pygame.SRCALPHA)
                fl.fill((255, 255, 255, int(200 * (1 - v / .08))))
                s.blit(fl, (left, top), special_flags=pygame.BLEND_RGBA_ADD)
            for ty in range(0, h, 8):
                for tx in range(0, w, 8):
                    n = (tx // 8) * 7 + (ty // 8) * 13
                    vx = (tx + 4 - w / 2) * 1.2 + (n * 37 % 21 - 10) * 2
                    vy = (ty + 4 - h / 2) * .6 - 30 - (n * 13 % 17) * 3
                    tile = img.subsurface((tx, ty, min(8, w - tx), min(8, h - ty))).copy()
                    tile.set_alpha(int(255 * (1 - v) ** .8))
                    s.blit(tile, (left + tx + vx * v * 1.3, top + ty + vy * v * 1.3 + 250 * v * v))
        for i in range(14):
            k2 = u * 1.5 - i * .05
            if 0 < k2 < .5:
                gx, gy = x + (((i * 41) % 100) - 50) / 100 * w * .8, y - h * (((i * 29) % 90) + 5) / 100
                a = 1 - 2 * abs(k2 - .25)
                for dx, dy in ((-5, 0), (5, 0), (0, -5), (0, 5)):
                    rd.line(s, (255, 255, 255), (gx, gy), (gx + dx * a, gy + dy * a))
    else:                                                                     # the Hollow Monarch
        for ry in range(0, h, 3):
            dist = abs(ry / h - .5) * 2
            loc = max(0.0, min(1.0, (u * 1.7 - .35 - dist * .7) / .5))
            if loc >= 1:
                continue
            row = _tinted(img.subsurface((0, ry, w, min(3, h - ry))), (255 - int(60 * loc), 255 - int(130 * loc), 255), (int(60 * loc), 0, int(90 * loc)))
            row.set_alpha(int(255 * (1 - loc)))
            s.blit(row, (left + int(math.sin(ry * .4 + t * 8) * 4 * loc), top + ry - int(loc * 34)))
        if .25 < u < .6:                                                       # the orb in his chest flares
            a = 1 - abs(u - .42) / .17
            glow = soft_circle(26, (210, 150, 255), int(130 * max(0, a)))
            s.blit(glow, (int(x) - 26, int(y - h * .3) - 26))
        draw_vapor(s, int(x), int(y - h * .5), int(w * .3), t, max(0.0, min(1.0, (u - .2) * 2.5) * (1 - max(0.0, u - .8) * 5)), 70)
        if u < .3:
            for side in (-1, 1):
                draw_vapor(s, int(x + side * w * .42), int(y - h * .4), 10, t, .35 * (1 - u / .3), 40)


def shard_impact(s, realm, vt, t):
    """A shard streaks down, strikes the ground and the realm answers: vines and grass, lava fissures and rock, ice crystals."""
    gx, gy, T = 320, 198, .6
    k = min(1.0, vt / T) ** 2
    imp = max(0.0, vt - T)
    g = min(1.0, imp / 1.4)
    g = 1 - (1 - g) ** 2.2
    core = SHARD_COLORS[realm]
    light = ((150, 240, 150), (255, 190, 90), (210, 240, 255))[realm]
    ov = pygame.Surface((W, 240), pygame.SRCALPHA)
    rd = pygame.draw
    if imp > 0:
        for rx, a in ((84, 30), (58, 46), (34, 70)):                         # glow pooling on the ground
            rx = rx * (.4 + .6 * g)
            rd.ellipse(ov, (*core, a), (gx - rx, gy - rx * .24, rx * 2, rx * .48))
        for off in (0, .2):                                                  # shockwave rings, flattened to the ground
            u = imp - off
            if 0 < u < 1.1:
                rx = u * 250
                rd.ellipse(ov, (*light, int(210 * (1 - u / 1.1))), (gx - rx, gy - rx * .2, rx * 2, rx * .4), 3 if u < .5 else 2)
    s.blit(ov, (0, 0))
    ov = pygame.Surface((W, 240), pygame.SRCALPHA)
    flick = .5 + .5 * math.sin(t * 9)
    if realm == 0 and imp > 0:
        for i in range(18):                                                  # grass bursts up around the impact
            bx = gx + (i - 8.5) * 15 + ((i * 7) % 5 - 2)
            hh = (9 + (i * 7) % 13) * g * (1.1 - abs(i - 8.5) / 14)
            if hh > 1:
                sway = math.sin(t * 2 + i) * 2
                rd.polygon(s, (52, 120, 56), [(bx - 3, gy + 3), (bx + sway, gy + 3 - hh), (bx + 3, gy + 3)])
                rd.line(s, (130, 205, 90), (bx, gy + 2), (bx + sway, gy + 3 - hh))
        for i in range(8):                                                   # vines climb toward the shard
            side = i % 2 * 2 - 1
            x0 = gx + side * (12 + (i // 2) * 20)
            n = int(11 * g)
            pts = []
            for j in range(n + 1):
                u = j / 10
                pts.append((x0 - side * u * (x0 - gx) * .7 + math.sin(u * 5 + i * 1.3 + t * 1.5) * 6, gy - u * (52 + (i % 3) * 14)))
            if len(pts) > 1:
                rd.lines(s, (36, 96, 48), False, pts, 4)
                rd.lines(s, (92, 170, 70), False, pts, 2)
                for px, py in pts[2::2]:
                    d = 1 if int(px) % 2 else -1
                    rd.polygon(s, (110, 200, 84), [(px, py), (px + 8 * d, py - 5), (px + 3 * d, py + 3)])
                    rd.line(s, (190, 240, 140), (px, py), (px + 6 * d, py - 3))
    elif realm == 1 and imp > 0:
        for rk, (ox, hmax, w, lean) in enumerate(((0, 112, 30, 6), (-66, 78, 22, -7), (70, 88, 24, 8), (-34, 52, 16, 4), (38, 48, 15, -4))):
            h = hmax * min(1.0, imp * 1.5 - rk * .06) ** .6 if imp * 1.5 > rk * .06 else 0
            if h > 2:                                                        # basalt spires punching out of the ground
                x = gx + ox
                tip = (x + lean, gy - h)
                rd.polygon(s, (40, 24, 30), [(x - w, gy), (x - w * .55, gy - h * .68), tip, (x + w * .6, gy - h * .55), (x + w, gy)])
                rd.polygon(s, (92, 58, 54), [(x - w, gy), (x - w * .55, gy - h * .68), tip, (x - 2, gy - h * .45), (x - 3, gy)])
                rd.line(s, (150, 96, 70), (x - w * .55, gy - h * .68), tip)
                rd.line(s, (255, int(100 + 60 * flick), 30), (x - w, gy), (x + w, gy), 2)
                rd.line(s, (255, 150, 50), (x + 2, gy - h * .1), (x + lean * .4, gy - h * .5))
        ext = g ** .8
        for i in range(9):                                                   # glowing fissures spreading across the ground
            a = i * 2 * math.pi / 9 + .35
            dx, dy = math.cos(a), math.sin(a) * .26
            pts = []
            for j in range(9):
                u = j / 8 * ext
                off = ((i * 13 + j * 7) % 5 - 2) * 2.2 * (j > 0)
                pts.append((gx + dx * 165 * u - dy * off, gy + dy * 165 * u + dx * off * .3))
            rd.lines(s, (28, 10, 12), False, pts, 8)
            rd.lines(s, (255, 96, 28), False, pts, 5)
            rd.lines(s, (255, 214, 110) if flick > .4 else (255, 170, 70), False, pts, 2)
        st = min(1.0, imp * 2)
        for i in range(34):                                                  # a lava fountain
            u = (imp * 1.3 + i / 34 + (i % 3) * .11) % 1
            hh = (70 + (i * 11) % 7 * 12) * st
            x = gx + (((i * 37) % 11) - 5) * 9 * u * (.5 + st * .5)
            y = gy - 4 * hh * u * (1 - u)
            rd.rect(s, (255, 235, 150) if i % 5 == 0 else (255, 120 + (i % 4) * 25, 30), (int(x), int(y), 3 if i % 3 else 2, 3 if i % 3 else 2))
        for i in range(14):                                                  # dark smoke curling up
            u = (t * .22 + i * .0718) % 1
            r_ = int(10 + u * 18)
            ov.blit(soft_circle(r_, (46, 34, 44), int(120 * (1 - u))), (int(gx + math.sin(t + i * 1.7) * 16 * u * 2) - r_, int(gy - 70 - u * 95) - r_))
    elif realm == 2 and imp > 0:
        fr = 150 * g
        rd.ellipse(ov, (225, 245, 255, 90), (gx - fr, gy - fr * .2, fr * 2, fr * .4))      # frost creeping over the ground
        rd.ellipse(ov, (255, 255, 255, 120), (gx - fr, gy - fr * .2, fr * 2, fr * .4), 2)
        for i in range(10):
            ang = i * 2.4
            fx, fy = gx + math.cos(ang) * fr * (.3 + .7 * ((i * 7) % 10) / 10), gy + math.sin(ang) * fr * .17
            rd.line(ov, (255, 255, 255, 150), (fx - 5, fy), (fx + 5, fy))
            rd.line(ov, (255, 255, 255, 150), (fx - 3, fy - 2), (fx + 3, fy + 2))
            rd.line(ov, (255, 255, 255, 150), (fx - 3, fy + 2), (fx + 3, fy - 2))
        crystals = ((-118, 40, 11, -4), (-86, 58, 13, -3), (-54, 76, 14, -3), (-26, 92, 15, -2), (0, 108, 17, 0),
                    (26, 90, 15, 2), (54, 74, 14, 3), (86, 56, 13, 3), (118, 38, 11, 4))
        order = sorted(range(9), key=lambda i: -crystals[i][1])
        for rk, i in enumerate(order):
            ox, hmax, w, lean = crystals[i]
            gi = min(1.0, max(0.0, imp * 1.4 - abs(ox) / 260)) ** .55
            h = hmax * gi
            if h < 3:
                continue
            x, b = gx + ox, gy + 2 - abs(ox) * .03
            tip = (x + lean, b - h)
            sh = (x - w, b - h * .6), (x + w, b - h * .6)
            rd.polygon(s, (110, 160, 215), [(x - w, b), sh[0], tip, (x, b - h * .25), (x, b)])                # shaded facet
            rd.polygon(s, (214, 240, 255), [(x + w, b), sh[1], tip, (x, b - h * .25), (x, b)])                # lit facet
            rd.polygon(s, (255, 255, 255), [(x + w * .35, b - 2), (x + w * .55, b - h * .55), tip, (x + w * .15, b - h * .5)])
            rd.lines(s, (70, 118, 190), True, [(x - w, b), sh[0], tip, sh[1], (x + w, b)], 1)
            rd.line(s, (160, 205, 245), (x, b - h * .25), tip)
            if gi >= 1 and int(t * 3 + i) % 4 == 0:                           # a glint travels the tips
                rd.line(s, (255, 255, 255), (tip[0] - 5, tip[1]), (tip[0] + 5, tip[1]))
                rd.line(s, (255, 255, 255), (tip[0], tip[1] - 5), (tip[0], tip[1] + 5))
        for i in range(16):                                                  # a cold mist rolls out along the ground
            u = (t * .12 + i * .0625) % 1
            r_ = int(14 + u * 12)
            ov.blit(soft_circle(r_, (225, 242, 255), int(70 * (1 - abs(u - .5) * 2))), (int(gx - 170 + u * 340) - r_, int(gy - 6 + math.sin(i * 2.1) * 5) - r_))
    cols = (((120, 200, 90), (60, 130, 60), (200, 245, 150)), ((70, 44, 44), (255, 140, 50), (255, 220, 120)),
            ((235, 248, 255), (150, 200, 240), (255, 255, 255)))[realm]
    for i in range(24):                                                      # debris flung out of the impact
        if imp <= 0 or imp > 1.4:
            break
        ang = -math.pi * (.1 + .8 * ((i * 7) % 24) / 23)
        v = 90 + ((i * 13) % 9) * 17
        px, py = gx + math.cos(ang) * v * imp * 1.25, gy + math.sin(ang) * v * imp + 330 * imp * imp * .5
        if py < gy + 4:
            sz = 2 + i % 3
            col = cols[i % 3]
            if realm == 2:
                rd.polygon(s, col, [(px, py - sz - 1), (px + sz, py + 1), (px - sz, py + 1)])
            else:
                rd.rect(s, col, (int(px), int(py), sz, sz))
    sy = -30 + (gy - 8 + 30) * k if imp <= 0 else (gy - 8) - (gy - 8 - 166) * g
    if imp <= 0:                                                             # the streak
        rd.polygon(ov, (*light, 110), [(gx - 6, sy), (gx + 6, sy), (gx, sy - 220)])
        rd.polygon(ov, (255, 255, 255, 190), [(gx - 2, sy), (gx + 2, sy), (gx, sy - 140)])
    else:
        bob = math.sin(t * 3) * 3 * g
        sy += bob
    for r_, a in ((38, 28), (27, 46), (18, 70)):                             # glow around the shard
        rd.circle(ov, (*core, a), (gx, int(sy)), r_)
    s.blit(ov, (0, 0))
    draw_shard(s, gx, sy, realm, True, 26)
    if 0 < imp < .25:
        fl = pygame.Surface((W, 240), pygame.SRCALPHA)
        fl.fill((255, 255, 255, int(190 * (1 - imp / .25))))
        s.blit(fl, (0, 0))


INTRO_STEP = [0, 0.0]      # which realm's shard is landing in the intro (advanced by clicks), and time since


def draw_intro(s, t, line, lt, hero):
    """Storyboard for the opening: the Monarch's rage, the shards landing in each realm, and the one who stood unfazed."""
    cx = 320
    if line <= 2:
        scene_bg(s, 3, t)
        o = {"gems": (False,) * 3, "crown": lt < .15} if line == 2 else {}
        img = monarch_image(t, .15 + .25 * math.sin(t * 2) + (.5 if line == 2 else 0), 0, 3 if line == 2 else 1, 1, False, o)
        big = pygame.transform.scale(img, (228, 186))
        r = big.get_rect(midbottom=(cx, 226 + math.sin(t * 1.4) * 5))
        s.blit(big, r)
        if line == 1:
            veil = pygame.Surface((W, 240), pygame.SRCALPHA)
            veil.fill((120, 0, 30, min(70, int(lt * 40))))
            s.blit(veil, (0, 0))
        if line == 2:                                                       # he screams and the crystals burst from his crown
            if lt < .35:
                fl = pygame.Surface((W, 240))
                fl.fill((255, 255, 255))
                fl.set_alpha(int(255 * (1 - lt / .35)))
                s.blit(fl, (0, 0))
            dt = lt - .15                                                   # his crown breaks apart and rains down around him
            ccx, ccy = r.x + 115, r.y + 27
            for i in range(30):
                if dt > 0:
                    a = i * 2.4 + .5
                    v = 40 + (i * 29) % 110
                    x, y = ccx + math.cos(a) * v * dt * 1.5, ccy + math.sin(a) * v * dt * .5 + 110 * dt * dt
                    if y < 240:
                        rr = dt * 6 + i
                        pygame.draw.polygon(s, (235, 195, 85) if i % 3 else (255, 235, 150),
                                            [(x + math.cos(rr) * 8, y + math.sin(rr) * 8), (x + math.cos(rr + 2.2) * 6, y + math.sin(rr + 2.2) * 6),
                                             (x + math.cos(rr + 4) * 5, y + math.sin(rr + 4) * 5)])
            for i, tx, ty in ((0, -80, 190), (1, 330, -60), (2, 720, 160)):
                x0, y0 = r.x + 3 * (33 + 5 * i), r.y + 3 * 13
                k = min(1, max(0, (lt - .1) / 1.5)) ** 1.4
                x, y = x0 + (tx - x0) * k, y0 + (ty - y0) * k
                for j in range(1, 7):
                    s.fill(SHARD_COLORS[i], (int(x - (tx - x0) * .03 * j), int(y - (ty - y0) * .03 * j), 5 - j // 2, 5 - j // 2))
                draw_shard(s, x, y, i, True, 16)
        return
    realm = INTRO_STEP[0] if line == 3 else 0
    scene_bg(s, realm, t)
    if line == 3:                                                           # a shard lands in each realm
        shard_impact(s, realm, INTRO_STEP[1] % 2.4, t)
    elif line == 4:                                                         # creatures fall into a rage
        veil = pygame.Surface((W, 240), pygame.SRCALPHA)
        veil.fill((50, 0, 10, 110))
        s.blit(veil, (0, 0))
        for i in range(9):
            if lt > i * .25:
                x, y = 40 + (i * 71) % 560, 120 + (i * 37) % 90
                on = 255 if int(t * 5 + i) % 7 else 80
                for dx in (-5, 5):
                    pygame.draw.polygon(s, (255, 40, 40), [(x + dx - 3, y), (x + dx + 3, y - 2), (x + dx + 3, y + 2)])
                    s.fill((255, 200, 120), (x + dx, y - 1, 1, 2))
    else:                                                                   # one who is unfazed
        img = hero_sprite(hero.look, hero.gear, 5)
        s.blit(img, img.get_rect(midbottom=(cx, 232 + math.sin(t * 1.6) * 1.5)))


def draw_summon(s, t, line, lt, hero):
    """The Monarch lifts a hand and drags the crown to him with his mind."""
    scene_bg(s, 3, t)
    k = 0.0 if line < 2 else 1.0 if line > 2 else min(1.0, lt / 2.8)
    k = k * k * (3 - 2 * k)
    wind = (0, .45, 1, .8, .9)[min(line, 4)]
    img = monarch_image(t, wind, 0, 1, 1, False, {"crown": k >= 1})
    big = pygame.transform.scale(img, (228, 186))
    r = big.get_rect(midbottom=(498, 224 + math.sin(t * 1.4) * 5))
    s.blit(big, r)
    hero_img = hero_sprite(hero.look, hero.gear, 4)
    s.blit(hero_img, hero_img.get_rect(midbottom=(132 + (16 if line == 3 else 0), 226)))
    if k < 1:
        hand = (r.x + 48, r.y + 78 - int(wind * 6))
        x0, y0, x1, y1 = 196, 104, r.x + 115, r.y + 27
        x, y = x0 + (x1 - x0) * k, y0 + (y1 - y0) * k - math.sin(k * math.pi) * 34
        if line >= 2:
            for i in range(3):                                              # his will, as wavering strands
                pts = [(hand[0] + (x - hand[0]) * j / 10, hand[1] + (y - hand[1]) * j / 10 + math.sin(t * 9 + j * .9 + i * 2) * 5) for j in range(11)]
                pygame.draw.lines(s, (210, 150, 255) if i != 1 else (255, 230, 255), False, pts, 2 if i != 1 else 1)
        shake = int(math.sin(t * 40) * (1 + 3 * (line == 2)))
        img = crown_image(4)
        s.blit(img, img.get_rect(center=(int(x) + shake, int(y))))


def draw_scene(s, region, picture, speaker, t, progress, hero, line=0, lt=0.0, dead=False):
    """The animated stage above the dialogue box."""
    if picture == "shatter":
        s.fill((10, 6, 22))
        return draw_intro(s, t, line, lt, hero)
    if picture == "summon":
        return draw_summon(s, t, line, lt, hero)
    scene_bg(s, region, t)
    for i in range(40):                            # drifting motes
        x, y = (i * 97 + t * (6 + i % 8)) % W, (i * 61 - t * (4 + i % 6)) % 240
        s.fill(SHARD_COLORS[i % 3], (int(x), int(y), 2, 2))
    cx, cy = 320, 112
    if speaker == "Hollow Monarch" or picture == "summon":       # he looms behind it all
        img = boss_frame("scene_monarch", monarch_image, t, .4 + .4 * math.sin(t * 2), 0, 1, 1 if picture == "summon" else 0)
        big = pygame.transform.scale(img, (228, 186))
        x = 498 if picture == "summon" else cx
        s.blit(big, big.get_rect(midbottom=(x, 224 + math.sin(t * 1.4) * 5)))
        if picture != "summon":
            cy = 40
    elif speaker in ("Thorn Lord", "Ember Tyrant", "Frost Queen"):
        fn = {"Thorn Lord": thornlord_image, "Ember Tyrant": tyrant_image, "Frost Queen": queen_image}[speaker]
        if dead:                                                     # after the fight: wilted, cooled or frozen and fading
            img = boss_frame("scene_dead_" + speaker, lambda *a, f=fn: f(*a, 1.0), t, 0, 0, 1, 0)
            if speaker == "Frost Queen":
                img = img.copy()
                img.set_alpha(int(190 + 25 * math.sin(t * 2)))
        else:
            img = boss_frame("scene_boss", fn, t, 0, 0, 1, 0)
        s.blit(img, img.get_rect(midbottom=(480, 226)))
    if picture == "shatter":                       # one crown breaking into three
        k = max(0, min(1, progress * 2.2 - .5))
        if k < .05:
            draw_crown(s, cx, cy, t, (0, 1, 2))
        else:
            for i, (dx, dy) in enumerate(((-250, 62), (0, 92), (250, 50))):
                x, y = cx + dx * k, cy + dy * k + math.sin(t * 3 + i) * 5
                for j in range(1, 6):
                    s.fill(SHARD_COLORS[i], (int(x - dx * k * j * .05), int(y - dy * k * j * .05), 4 - j // 2, 4 - j // 2))
                draw_shard(s, x, y, i, True, 16)
    elif picture == "shard":                       # the claimed shard turning above the land
        i = region
        for j in range(14):
            a = t * .9 + j * math.tau / 14
            pygame.draw.line(s, SHARD_COLORS[i], (cx - 120 + math.cos(a) * 34, 110 + math.sin(a) * 34),
                             (cx - 120 + math.cos(a) * (50 + j % 3 * 10), 110 + math.sin(a) * (50 + j % 3 * 10)), 2)
        draw_shard(s, cx - 120, 110 + math.sin(t * 2) * 5, i, True, 28)
        img = hero_sprite(hero.look, hero.gear, 4)
        s.blit(img, img.get_rect(midbottom=(80, 232)))
    elif picture == "crown":                       # three spiral together
        k = max(0, min(1, progress * 2 - .2))
        if k < 1:
            for i in range(3):
                a = t * (2 + 3 * k) + i * math.tau / 3
                d = 80 * (1 - k)
                draw_shard(s, cx + math.cos(a) * d, cy + math.sin(a) * d * .7, i, True, 18)
        else:
            draw_crown(s, cx, cy - int(progress * 40) + 20, t, (0, 1, 2))
    else:                                          # the crown strains toward its old master
        img = hero_sprite(hero.look, hero.gear, 4)
        s.blit(img, img.get_rect(midbottom=(132, 226)))
        pull = 20 + math.sin(t * 3) * 14 + progress * 40
        x, y = 190 + pull + math.sin(t * 31) * 2, 100 + math.sin(t * 27) * 2
        for i in range(3):
            pygame.draw.line(s, SHARD_COLORS[i], (x + 30, y - 6 + i * 8), (440, 90 + i * 22 + math.sin(t * 9 + i) * 6))
        draw_crown(s, int(x), int(y), t, (0, 1, 2))


def crown_pixels(gems=(True, True, True)):
    """The Triune Crown as 21x12 pixel art: outlined gold with three sockets that hold the shards."""
    key = ("crownpx", tuple(gems))
    if key not in _sprites:
        c = pygame.Surface((21, 12), pygame.SRCALPHA)
        d = pygame.draw
        o, g, hi, sh, void = (84, 52, 20), (232, 176, 52), (255, 238, 160), (168, 112, 34), (26, 14, 36)
        d.polygon(c, o, [(0, 11), (0, 2), (5, 6), (10, 0), (15, 6), (20, 2), (20, 11)])
        d.polygon(c, g, [(1, 10), (1, 4), (5, 8), (10, 2), (15, 8), (19, 4), (19, 10)])
        d.line(c, o, (1, 8), (19, 8))
        c.fill(sh, (1, 9, 19, 2))
        for x, y, h in ((1, 4, 3), (10, 2, 2), (19, 4, 2)):            # light catching each point
            c.fill(hi, (x, y, 1, h))
        c.set_at((6, 7), hi)
        c.set_at((14, 7), sh)
        for i, x in enumerate((5, 10, 15)):
            c.fill(void, (x - 1, 9, 3, 2))
            if gems[i]:
                c.fill(SHARD_COLORS[i], (x - 1, 9, 3, 2))
                c.set_at((x - 1, 9), (255, 255, 255))
            else:
                c.set_at((x - 2, 9), o)
                c.set_at((x + 2, 9), o)
        _sprites[key] = c
    return _sprites[key]


def crown_image(scale, gems=(True, True, True)):
    key = ("crownimg", scale, tuple(gems))
    if key not in _sprites:
        c = crown_pixels(gems)
        _sprites[key] = pygame.transform.scale(c, (c.get_width() * scale, c.get_height() * scale))
    return _sprites[key]


def draw_crown(s, x, y, t, gems):
    glow = 3 + math.sin(t * 4) * 2
    img = crown_image(4, tuple(i in gems for i in range(3)))
    r = img.get_rect(center=(x, y))
    halo = pygame.Surface((r.w + 44, r.h + 44), pygame.SRCALPHA)
    pygame.draw.ellipse(halo, (255, 240, 180, int(40 + glow * 6)), halo.get_rect())
    s.blit(halo, (r.x - 22, r.y - 22))
    s.blit(img, r)
    for px in (r.x + 4, r.centerx, r.right - 4):
        draw_twinkle(s, px, r.y + 2, int(3 + glow), (255, 245, 200))


# ===================== BATTLE =====================
class Enemy:
    def __init__(self, kind, spot, scaling, layout=None):
        self.kind, self.d = kind, ENEMIES[kind]
        self.max = self.hp = round(self.d["hp"] * scaling)
        self.dmg = self.d["dmg"] * scaling
        self.spot = spot
        self.x, self.y, depth = Battle.BOSS_SPOT if "boss" in self.d else (layout or Battle.SPOTS)[spot]
        self.scale = depth * (2.0 if "boss" in self.d else 2.2)
        self.delay = self.d["delay"]
        self.timer = random.uniform(0.2, 0.8) * self.delay
        self.phase = 1
        self.flash = self.recoil = self.lunge = self.fade = self.silence = self.frozen = 0.0
        self.burn_t = self.burn_dps = self.burn_acc = 0.0
        self.healer = self.d.get("ai") == "healer"
        self.mods = {INNATE[kind]} if kind in INNATE else set()
        self.boss = BOSSES.get(kind)
        self.mode, self.hole_t, self.guard_t = None, 0.0, 0.0
        self.cast, self.cool, self.struck_yet = None, 0.0, False     # special attack timing
        self.volley = []
        self.ice, self.ice_max = 0.0, 1.0                 # the ice shield's remaining strength
        self.warded, self.hush = set(), 0.0               # phases that have used the ice shield
        if self.boss:
            self.delay = self.boss["delay"]
            self.timer = 0.0
        self.brute = self.d.get("ai") == "heavy" and "boss" not in self.d

    def rect(self):
        if self.boss:
            if self.boss.get("minor"):
                return pygame.Rect(self.x - 34, self.y - 80, 68, 80)
            return pygame.Rect(self.x - 52, self.y - 112, 104, 112)
        return enemy_sprite(self.kind, self.scale).get_rect(midbottom=(self.x, self.y))

    def immune(self):
        b = self.boss
        if not b or self.cast is None:
            return False
        if self.mode == "hole":
            return self.cast >= b["hole"]["charge"]
        return False

    def traits(self):
        lines = []
        for m in sorted(self.mods):
            why = CARRIERS[m].get(self.kind)
            lines += ([f"{why}:"] if why else []) + [f"{MODS[m][0]} - {MODS[m][2]}"]
        return lines + self.nature()

    def nature(self):
        if self.boss:
            return [self.boss["note"]]
        if self.healer:
            return ["Heals allies. WEAK to magic."]
        if self.brute:
            return ["Resists 25% physical damage.", "SMASH ignores armor."]
        return ["SMASH ignores armor."] if self.d.get("ai") == "heavy" else []


class Battle:
    # x, ground y, depth (view coords). Filled in this order: front centre, two behind, two at the front sides
    SPOTS = [(478, 156, 1.0), (434, 116, .8), (524, 114, .8), (388, 148, .92), (570, 148, .92)]
    BOSS_SPOT = (490, 146, 1.0)                                   # bosses loom at the back
    GUARD_SPOTS = [(402, 158, .94), (582, 156, .92), (372, 118, .76), (608, 114, .74)]
    THRONE_SPOTS = [(394, 162, .94), (592, 162, .92), (322, 120, .76), (612, 112, .74)]   # the Monarch's guard
    HERO = (130, 190)

    def __init__(self, hero, node, custom=None):
        self.hero, self.node = hero, node
        self.name, self.region, _, self.scaling, self.ilvl, _, self.waves = NODES[node]
        self.mode = self.scales = self.heal_share = self.story = None     # Hollow Palace / Boss Rush runs bring their own spec
        self.floor = 0
        if custom:
            self.name, self.scaling, self.ilvl, self.waves = custom["name"], custom["scaling"], custom["ilvl"], custom["waves"]
            self.region = 3
            self.mode, self.floor, self.scales = custom["mode"], custom.get("floor", 0), custom.get("scales")
            self.heal_share, self.story = custom.get("heal"), custom.get("story")
        self.st = hero.stats()
        self.hp = self.st["life"]
        self.wave, self.enemies, self.target = -1, [], None
        self.timer = self.lunge = self.flash = self.shake = self.t = 0.0
        self.floats, self.parts, self.loot = [], [], []
        self.xp = self.ups = 0
        self.over, self.end_t, self.new_shard = None, 0.0, None
        self.swings, self.undied, self.first_clear, self.phantom = 0, False, False, False
        self.used, self.struck = set(), None
        self.ripples, self.glass, self.shield_wait, self.layout = [], [], 0.0, self.SPOTS
        self.fx, self.crystal, self.last_click = [], 0, (None, -9.0)
        self.cast_fx = None          # [shard, age, targets] while an ability animates
        # jewels already taken from their bosses in an earlier fight (3 = the Monarch's)
        self.taken = set(hero.shards) | ({3} if FINAL_NODE in hero.cleared else set())
        self.speech, self.speech_t, self.jewel = "", 0.0, None
        self.speech_tint = (40, 30, 55)
        self.fight_t = 0.0           # seconds of actual fighting (waves' breathers excluded)
        self.next_wave()

    def refresh(self):
        frac = self.hp / self.st["life"]
        self.st = self.hero.stats()
        self.hp = max(1, frac * self.st["life"])
        self.shield = min(self.shield, self.st["shield"])

    def heal(self, share):
        self.gain(self.st["life"] * share)

    def gain(self, amount):
        over = self.hp + amount - self.st["life"]
        self.hp = min(self.st["life"], self.hp + amount)
        if over > 0 and self.hero.bonus("grace"):
            self.shield = min(self.st["shield"], self.shield + over)
    def next_wave(self):
        self.wave += 1
        self.shield = getattr(self, "shield", 0)
        if self.scales:
            self.scaling = self.scales[self.wave]
        if self.wave:
            self.heal(self.heal_share if self.heal_share is not None else
                      (THRONE_HEAL if self.node == FINAL_NODE else WAVE_HEAL) + self.hero.bonus("wave_heal"))
        self.t, self.target = 0.0, None
        self.shield = self.st["shield"]
        self.steps = self.hero.bonus("step")
        self.fire_t, self.slash_used, self.last_click = 0.0, False, (None, -9.0)
        self.fx = []
        self.poison_t = self.burn_t = self.burn_dps = self.shield_wait = 0.0
        self.ripples, self.glass = [], []
        wave = self.waves[self.wave]
        self.enemies = []
        specs = [k.split(":") for k in wave if not k.startswith("+")]
        self.layout = self.GUARD_SPOTS if any("boss" in ENEMIES[k[0]] for k in specs) else self.SPOTS
        if any(k[0] == "monarch" for k in specs):
            self.layout = self.THRONE_SPOTS
        slot = 0
        for kind, *fixed in specs:                  # "thornlord:poison" always carries poison
            boss = "boss" in ENEMIES[kind]
            self.enemies.append(Enemy(kind, -1 if boss else slot, self.scaling, self.layout))
            slot += not boss
            self.enemies[-1].mods.update(fixed)
            if kind in BOSSES and not BOSSES[kind].get("minor"):
                self.speech_tint = BOSSES[kind]["banner"]
                bare = BOSSES[kind].get("jewel") in self.taken
                self.say(REMATCH[kind] if bare and kind in REMATCH else BOSSES[kind]["intro"], 4.0)
        if self.mode == "trial":                    # four bosses share the stage: the Monarch looms, the wardens stand in front
            for e in self.enemies:
                x, y, depth = {"monarch": (505, 126, 1.0), "thornlord": (410, 176, .7), "tyrant": (596, 176, .7), "queen": (326, 150, .62)}[e.kind]
                e.x, e.y, e.scale = x, y, depth * 2.0
        for mod in (k[1:] for k in wave if k.startswith("+")):     # a random creature that suits the ability
            able = [e for e in self.enemies if e.kind in CARRIERS[mod] and mod not in e.mods]
            if able:
                fewest = min(len(e.mods) for e in able)
                random.choice([e for e in able if len(e.mods) == fewest]).mods.add(mod)

    def say(self, line, secs=3.0):
        self.speech, self.speech_t = line, secs

    def living(self):
        return [e for e in self.enemies if e.hp > 0]

    def aim(self):
        alive = self.living()
        exposed = [e for e in alive if not e.immune()]
        if self.target in alive and (self.target in exposed or not exposed):
            return self.target
        return random.choice(exposed or alive)

    def number(self, x, y, msg, color, size=18):
        """Floating text placed in the nearest free spot, so it never covers other text or the HUD.
        All floats rise at the same speed, so a spot that is free now stays free."""
        w, h = len(msg) * size * 0.48 + 6, size * 0.75
        taken = [pygame.Rect(0, 0, 192, 84), pygame.Rect(532, 0, 108, 44)]
        if self.speech_t > 0:
            taken.append(pygame.Rect(194, 0, 340, 26))
        if self.wave == 0 and self.t < STORY_TIME:
            taken.append(pygame.Rect(194, 2, 340, 52))
        taken += [pygame.Rect(0, 0, f[6], f[4] * 0.75).move(f[0] - f[6] / 2, f[1] - f[4] * 0.375) for f in self.floats]
        for dx, dy in sorted(((dx, dy) for dx in range(-165, 166, 33) for dy in range(-112, 113, 14)),
                             key=lambda o: abs(o[0]) * 1.2 + abs(o[1])):
            r = pygame.Rect(0, 0, w, h)
            r.center = (int(x + dx), int(y + dy))
            if r.left >= 2 and r.right <= W - 2 and r.top >= 28 and r.bottom <= 172 and r.collidelist(taken) < 0:
                self.floats.append([r.centerx, r.centery, msg, color, size, 0.8, w])
                return
        # screen is completely full: skip this number rather than stack it

    def click(self, pos):
        for e in sorted(self.living(), key=lambda e: -e.y):
            if e.rect().inflate(8, 8).collidepoint(pos):
                last, when = self.last_click
                self.target = e
                if e is last and self.t - when <= DOUBLE_WINDOW and self.double_slash(e):
                    self.last_click = (None, -9.0)
                else:
                    self.last_click = (e, self.t)
                return

    def double_slash(self, e):
        """Two hits at once, once per wave. Overlapping a Double Strike makes four, never more."""
        if self.over or self.t < 0.8 or self.slash_used or self.hp <= 0 or not self.hero.bonus("dslash"):
            return False
        self.slash_used = True
        every, before = self.st["every"], self.swings
        quad = bool(every) and any((before + i) % every == 0 for i in (1, 2))
        self.swings += 2
        for i in range(4 if quad else 2):
            if self.living():
                self.swing(e, i)
        self.cleave_check(before)
        self.shake = 0.3 if quad else 0.15
        self.number(self.HERO[0] + 70, 70, "QUAD SLASH!" if quad else "DOUBLE SLASH!", (255, 235, 150), 22)
        return True
    def strike(self):
        self.swings += 1
        double = self.st["every"] and self.swings % self.st["every"] == 0
        self.swing()
        if double and self.living():
            self.swing(None, 1)
        self.cleave_check(self.swings - 1)

    def cleave_check(self, before):
        cleave = self.hero.bonus("cleave")
        if cleave and self.swings // 4 > before // 4:
            if len(self.living()) >= 3:
                cleave *= 1 + self.hero.bonus("crowd_cleave")
            for e in self.living():
                if e is not self.struck:
                    self.slash(e)
                    self.hurt(e, self.st["dmg"] * cleave, (255, 215, 130))

    def slash(self, e, n=0):
        """Queue a hit effect shaped by the equipped weapon."""
        w = self.hero.gear.get("weapon")
        r = e.rect()
        rarity = w["rarity"] if w else 0
        self.fx.append([w["kind"] if w else "Fist", r.centerx, r.centery, -0.07 * n, n, rarity])
        if rarity >= LEGENDARY:
            for _ in range(7 if rarity == LEGENDARY else 14 if rarity == 5 else 22):
                self.parts.append([r.centerx, r.centery, random.uniform(-110, 110), random.uniform(-130, 30),
                                   random.uniform(0.25, 0.6 if rarity == LEGENDARY else 0.9),
                                   random.choice([RARITIES[rarity][1], (255, 255, 255)] if rarity != 5 else [(255, 90, 40), (255, 200, 80), (255, 255, 255)])])
    def swing(self, e=None, n=0):
        e = e if e and e.hp > 0 else self.aim()
        self.struck = e
        st, bonus = self.st, self.hero.bonus
        crit = random.random() * 100 < st["crit"]
        mult = random.uniform(0.9, 1.1)
        if e.hp < e.max * 0.3:
            mult *= 1 + bonus("execute")
        if self.hp < st["life"] * 0.5:
            mult *= 1 + bonus("rage")
        if len(self.living()) >= 3:
            mult *= 1 + bonus("crowd")
        if self.phantom:
            mult *= 1 + bonus("phantom")
            self.phantom = False
        phys = st["dmg"] * (st["critx"] if crit else 1) * (0.75 if e.brute else 1)
        if crit:
            phys += st["dmg"] * bonus("smite")
            self.shake = 0.2
        magic = st["magic"] * ((2 + bonus("breaker")) if e.healer else 1) * mult
        if crit and bonus("spellcrit"):
            magic *= st["critx"]
        self.lunge = 0.2
        self.slash(e, n)
        near = sorted((a for a in self.living() if a is not e), key=lambda a: math.hypot(a.x - e.x, a.y - e.y))
        before = e.hp
        self.hurt(e, phys * mult, (255, 210, 60) if crit else (245, 245, 245), crit)
        if magic >= 1:
            if e.healer:
                e.silence = 2.0
            self.hurt(e, magic, (100, 230, 255))
            if bonus("splash"):
                for other in self.living():
                    if other is not e:
                        self.hurt(other, magic * bonus("splash"), (100, 230, 255))
        if bonus("leech"):
            self.gain((before - max(0, e.hp)) * bonus("leech"))
        if near and bonus("neighbor"):
            self.hurt(near[0], phys * mult * bonus("neighbor"), (255, 190, 120))
        if e.hp < 0 and bonus("overkill") and self.living():
            spare, e.hp = -e.hp, 0
            self.hurt(random.choice(self.living()), spare, (255, 150, 90))
        return e
    def hurt(self, e, dmg, color, big=False, pierce=False):
        if e.hp <= 0:
            return
        if e.ice > 0 and e.boss and e.cast is not None and e.cast >= e.boss["charge"]:     # the ice shield soaks the blow
            e.ice -= dmg
            self.number(e.x, e.rect().top + 20, "BLOCKED", (190, 235, 255), 18)
            e.flash = 0.06
            if e.ice <= 0:
                e.ice, e.cast, e.timer = 0.0, e.boss["charge"] + e.boss["ward"], 0.0
                self.number(e.x, e.rect().top, "SHIELD BROKEN!", (255, 255, 255), 24)
                self.shake = 0.3
            return
        if e.immune():
            if e.hush <= 0:
                e.hush = 0.45
                self.number(e.x, e.rect().top + 20, "IMMUNE", (190, 235, 255), 20)
            return
        bonus = self.hero.bonus
        if e.mods & {"rimed", "armored"} and not (pierce or bonus("pierce")):
            dmg *= 0.75
        if self.poison_t > 0:
            dmg *= 1 - POISON_CUT * (1 - bonus("poison_resist"))
        dmg = max(1, round(dmg))
        e.hp -= dmg
        e.flash, e.recoil = 0.1, 0.18
        self.number(e.x, e.rect().top, f"{dmg}{'!' if big else ''}", color, 26 if big else 19)
        if e.hp <= 0:
            self.kill(e)
        elif "boss" in e.d:
            self.boss_phase(e)

    def ability(self, i):
        """Crown shard abilities: keys 1-3, once per battle."""
        if self.over or self.t < 0.8 or i not in self.hero.shards or i in self.used or not self.living():
            return False
        self.used.add(i)
        main = self.aim()
        self.cast_fx = [i, 0.0, [(e.x, e.y) for e in ([main] if i == 0 else self.living())]]
        st, bonus = self.st, self.hero.bonus
        self.shake = 0.35
        self.number(320, 60, ABILITIES[i][0].upper() + "!", SHARD_COLORS[i], 28)
        if i == 0:
            dmg = (st["dmg"] + st["magic"]) * (4 + bonus("v_power"))
            for e in [main] + [a for a in self.living() if a is not main and bonus("v_all")]:
                share = 1 if e is main else bonus("v_all")
                hard = 0.75 if e.brute and not bonus("v_pierce") else 1
                self.burst(e, SHARD_COLORS[0])
                self.slash(e)
                self.hurt(e, dmg * share * hard, SHARD_COLORS[0], True, bool(bonus("v_pierce")))
        elif i == 1:
            for e in self.living():
                e.burn_t = 3 + bonus("e_time")
                e.burn_dps = (st["dmg"] * 0.6 + st["magic"] * 1.1) * (1 + bonus("e_heat")) * (1.5 if e.healer else 1)
                e.burn_acc = 0.0
                self.burst(e, SHARD_COLORS[1])
            if bonus("e_focus"):
                self.hurt(main, (st["dmg"] + st["magic"]) * bonus("e_focus"), SHARD_COLORS[1], True)
        else:
            self.crystal = 1 + int(bonus("c_hits"))
        return True
    def death(self, e):
        a, b = DEATH_COLORS.get(e.d.get("art"), ((230, 90, 90), (150, 30, 40)))
        for i in range(42):
            ang = random.uniform(-math.pi, 0) if i % 3 else random.uniform(-math.pi, math.pi)
            sp = random.uniform(40, 150)
            self.parts.append([e.x + random.uniform(-10, 10), e.y - 18 + random.uniform(-14, 8), math.cos(ang) * sp,
                               math.sin(ang) * sp - 30, random.uniform(.4, 1.0),
                               random.choice([a, a, b, tint(a, .5)])])

    def burst(self, e, color):
        for _ in range(16):
            self.parts.append([e.x, e.y - 18, random.uniform(-70, 70), random.uniform(-110, 10),
                               random.uniform(0.3, 0.8), random.choice([color, (255, 255, 255), (255, 230, 120)])])

    def boss_phase(self, e):
        """Phase 2 below 66%: summons help. Phase 3 below 33%: enraged."""
        frac = e.hp / e.max
        if e.phase == 1 and frac < 0.66:
            e.phase = 2
            if e.boss and "ward" in e.boss and e.cast is None:
                e.cool = 0.0
            self.summon(e.d["boss"], e)
            if e.boss:
                self.say(e.boss["phase2"])
            else:
                self.number(320, 40, "TO ME!", (255, 170, 60), 24)
        elif e.phase == 2 and frac < 0.33:
            e.phase = 3
            e.delay *= 0.75
            if e.boss and "ward" in e.boss and e.cast is None:
                e.cool = 0.0
            self.shake = 0.4
            if e.boss:
                self.say(e.boss["phase3"])
            else:
                self.number(320, 40, "ENRAGED!", (255, 80, 60), 26)

    def kill(self, e):
        self.hero.counts["kills"] = self.hero.counts.get("kills", 0) + 1
        self.hero.counts["k_" + e.kind] = self.hero.counts.get("k_" + e.kind, 0) + 1          # the bestiary's count for this creature
        e.fade = 0.4
        if e.boss:
            e.fade, e.cast, e.mode, e.ice = 0.9, None, None, 0.0
            if e.d.get("art") in BOSS_DEATH:
                e.fade = BOSS_DEATH[e.d["art"]]
                self.shake = max(self.shake, .3)
        if e.boss and not e.boss.get("minor"):
            self.say(e.boss["death"])
        if e.boss and "jewel" in e.boss and e.boss["jewel"] not in self.taken:
            self.jewel = [e.x, e.y - 92, 0.0, e.boss["jewel"]]
        if self.hero.bonus("echo"):
            self.slash_used = False
        if self.hero.bonus("radiance"):
            self.heal(self.hero.bonus("radiance"))
        xp = round(e.d["xp"] * self.scaling ** 0.6)
        self.xp += xp
        self.ups += self.hero.gain_xp(xp)
        self.death(e)
        if random.random() < 0.55 * (1 + self.st["luck"]):
            self.drop(e.x, e.y - 20)

    def special_item(self):
        """Palace and Rush loot. Mythical drops from floor 10 and Holy from floor 25; relics stop at Royal so the Triune Crown stays the best."""
        slot = random.choice(self.hero.open_slots() or SLOTS)
        if self.mode in ("rush", "trial"):
            w = [0, 0, 0, 0, 60, 35, 5] if self.mode == "rush" else [0, 0, 0, 0, 30, 55, 15]
        else:
            base = list(drop_weights(self.ilvl)) + [0] * 7
            f = self.floor
            keep = max(.15, 1 - f / 40)
            w = [x * keep for x in base[:5]] + [0 if f < 10 else min(20, (f - 9) * 1.5), 0 if f < 25 else min(15, f - 24)]
        r = random.choices(range(7), w)[0]
        if slot == "relic":
            r = min(r, 4)
        return make_item(self.ilvl, slot=slot, rarity=r)

    def drop(self, x, y):
        item = self.special_item() if self.mode else make_item(self.ilvl, luck=self.st["luck"], slots=self.hero.open_slots())
        self.loot.append(item)
        self.hero.give(item)
        self.number(x, y, "LOOT!", RARITIES[item["rarity"]][1], 20)

    def enemy_attack(self, e, special=False):
        hx = self.HERO[0]
        hurt = [a for a in self.living() if a.hp < a.max]
        if e.healer and hurt and e.silence <= 0:
            a = min(hurt, key=lambda a: a.hp / a.max)
            amount = min(a.max - a.hp, round(9 * self.scaling))
            a.hp += amount
            self.number(a.x, a.rect().top, f"+{amount}", (110, 240, 130))
            return
        e.lunge = 0.2
        if not (special and e.boss.get("nododge")) and (self.steps > 0 or random.random() < self.st["dodge"]):
            self.steps = max(0, self.steps - 1)
            self.number(hx + 45, 90, "DODGE", (150, 255, 140), 20)
            self.phantom = bool(self.hero.bonus("phantom"))
            if self.hero.bonus("whirl"):
                for a in self.living():
                    if a.hp > 0:
                        self.swing(a)
            elif self.hero.bonus("riposte"):
                self.swing(e)
            return
        # SMASH ignores armor; the Energy Shield soaks SMASH, poison and burn hits (never plain ones)
        smash = special or (e.d.get("ai") == "heavy" and not e.boss)
        pierce = smash and (not special or e.boss["pierce"])
        carried = e.mods & set(AILMENTS)
        hit = e.dmg * (e.boss["mult"] if special else 1)
        self.flash = 0.08
        if smash:
            self.shake = 0.35
        if self.crystal > 0:                         # Crystal Defense takes its cut first
            self.crystal -= 1
            blocked = hit * (0.5 + self.hero.bonus("c_block"))
            hit -= blocked
            self.number(hx + 62, 132, f"crystal {max(1, round(blocked))}", SHARD_COLORS[2], 17)
            for i in range(26 if not self.crystal else 8):   # facets chip, then burst on the last block
                a = i * 2.4
                self.glass.append([hx + math.cos(a) * 58, self.HERO[1] - 55 + math.sin(a) * 66, math.cos(a) * 70,
                                   math.sin(a) * 50 - 20, random.uniform(0.35, 0.75), random.randint(2, 5)])
            if self.hero.bonus("c_reflect"):
                self.hurt(e, blocked * self.hero.bonus("c_reflect") + self.st["dmg"], SHARD_COLORS[2])
        if (smash or carried or self.hero.bonus("bulwark")) and self.shield > 0:
            soaked = self.absorb(hit)
            hit -= soaked
            self.number(hx + 62, 112, f"block {max(1, round(soaked))}", (130, 210, 255), 17)
            if hit < 0.5:
                return                               # fully blocked: no ailment
        dmg = max(1, hit * (1 if pierce else 1 - self.st["reduce"]))
        self.hp -= dmg
        self.number(hx, 100, f"-{round(dmg)}", (215, 120, 255) if smash else (255, 100, 90), 20)
        if self.hero.bonus("thorns"):
            self.hurt(e, dmg * self.hero.bonus("thorns"), (170, 230, 120))
        if "poison" in carried:
            self.poison_t = STATUS_TIME
        if "burn" in carried:                        # refreshes, never stacks
            self.burn_dps = max(self.burn_dps if self.burn_t > 0 else 0, e.dmg * BURN_SHARE)
            self.burn_t = STATUS_TIME * (1 - self.hero.bonus("burn_resist"))
        self.cheat_death()

    def absorb(self, amount, ripple=True):
        """Soak damage with the Energy Shield and return how much it took."""
        cost = 1 - self.hero.bonus("shield_eff")
        soaked = min(amount, self.shield / cost)
        self.shield -= soaked * cost
        self.shield_wait = max(0.5, SHIELD_DELAY - self.hero.bonus("shield_wait"))
        if ripple:                                   # on the side facing the enemies
            a = random.uniform(-0.8, 0.7)
            self.ripples.append([BW / 2 + math.cos(a) * BW * 0.44, BH / 2 + math.sin(a) * BH * 0.44, 0.0])
        if self.shield < 0.5:
            self.shield = 0
            self.shatter()
        return soaked

    def shatter(self):
        hx, hy = self.HERO
        for i in range(34):
            a = i / 34 * math.tau
            x, y = hx + math.cos(a) * 54, hy - 60 + math.sin(a) * 60
            self.glass.append([x, y, math.cos(a) * random.uniform(30, 110), math.sin(a) * random.uniform(20, 90) - 30,
                               random.uniform(0.45, 0.85), random.randint(2, 5)])
        self.number(hx + 62, 82, "SHATTER!", (190, 235, 255), 19)

    def cheat_death(self):
        hx = self.HERO[0]
        if self.hp <= 0 and not self.undied and self.hero.bonus("undying"):
            self.undied = True
            self.hp = self.st["life"] * self.hero.bonus("undying")
            self.shield = self.st["shield"]
            self.number(hx, 70, "UNDYING!", (140, 255, 160), 24)

    def finish(self, result):
        self.over = result
        if result != "VICTORY":
            return
        if self.mode:
            return self.finish_special()
        if self.node in SHARD_NODES and SHARD_NODES[self.node] not in self.hero.shards:
            self.new_shard = SHARD_NODES[self.node]
            self.hero.shards.add(self.new_shard)
        if self.node not in self.hero.cleared:
            self.first_clear = True
            self.hero.skill_points += 1
        self.hero.cleared.add(self.node)
        for i in range(4 if self.node in SHARD_NODES else 2):
            self.drop(260 + i * 45, 60)

    def finish_special(self):
        c = self.hero.counts
        if self.mode == "palace":
            c["palace"] = max(c.get("palace", 0), self.floor)
            n = 1 + (self.floor % 5 == 0) + (self.floor % 10 == 0)
        elif self.mode == "trial":
            c["trial_clears"] = c.get("trial_clears", 0) + 1
            c["trial_time"] = round(min(c.get("trial_time", 9e9), self.fight_t), 1)
            n = 4
        else:
            c["rush_clears"] = c.get("rush_clears", 0) + 1
            c["rush_time"] = round(min(c.get("rush_time", 9e9), self.fight_t), 1)
            n = 3
        for i in range(n):
            self.drop(260 + i * 45, 60)

    def update(self, dt):
        self.t += dt
        for name in ("lunge", "flash", "shake"):
            setattr(self, name, max(0, getattr(self, name) - dt))
        for e in self.enemies:
            for name in ("flash", "recoil", "lunge", "fade", "silence", "hush"):
                setattr(e, name, max(0, getattr(e, name) - dt))
        for f in self.floats:
            f[1] -= 20 * dt
            f[5] -= dt
        for p in self.parts:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += 220 * dt
            p[4] -= dt
        self.floats = [f for f in self.floats if f[5] > 0]
        self.parts = [p for p in self.parts if p[4] > 0]
        for r in self.ripples:
            r[2] += dt
        self.ripples = [r for r in self.ripples if r[2] < 0.45]
        for g in self.glass:
            g[0] += g[2] * dt
            g[1] += g[3] * dt
            g[3] += 200 * dt
            g[4] -= dt
        self.glass = [g for g in self.glass if g[4] > 0]
        for f in self.fx:
            f[3] += dt
        if self.cast_fx:
            self.cast_fx[1] += dt
            if self.cast_fx[1] >= CAST_TIME:
                self.cast_fx = None
        self.fx = [f for f in self.fx if f[3] < SLASH_TIME]
        self.speech_t = max(0, self.speech_t - dt)
        if self.jewel:
            self.jewel[2] += dt
        if self.over or self.t < 0.8:  # intro
            return
        if self.hp <= 0:
            self.finish("DEFEAT")
            return
        if not self.living():
            self.end_t += dt
            if self.end_t > 0.8 and not (self.jewel and self.jewel[2] < JEWEL_TIME):
                self.end_t = 0
                if self.wave + 1 < len(self.waves):
                    self.next_wave()
                else:
                    self.finish("VICTORY")
            return
        self.fight_t += dt
        st, bonus = self.st, self.hero.bonus
        self.heal(bonus("regen") * dt)
        self.poison_t = max(0, self.poison_t - dt)
        if self.burn_t > 0:
            self.burn_t -= dt
            tick = self.burn_dps * dt
            if self.shield > 0:
                tick -= self.absorb(tick, random.random() < dt * 3)
            self.hp -= tick
            self.cheat_death()
        self.shield_wait = max(0, self.shield_wait - dt)
        if self.shield < st["shield"] and self.shield_wait <= 0:
            self.shield = min(st["shield"], self.shield + st["shield"] * SHIELD_REGEN * (1 + bonus("shield_regen")) * dt)
        for e in self.living():
            if e.burn_t > 0:
                e.burn_t -= dt
                e.burn_acc += e.burn_dps * dt
                if e.burn_t <= 0 or e.burn_acc >= e.burn_dps * 0.5:
                    self.hurt(e, e.burn_acc, (255, 150, 60))
                    e.burn_acc = 0.0
        if bonus("fireball"):
            self.fire_t += dt
            if self.fire_t >= bonus("fireball") * (0.5 if bonus("spellcrit") else 1):
                self.fire_t = 0
                for e in self.living():
                    self.hurt(e, st["magic"] * 1.5 + st["dmg"] * 0.6, (255, 140, 50))
                    self.burst(e, (255, 130, 40))
        self.timer += dt * (1 + (bonus("opening") if self.t < 4.8 else 0))
        if self.timer >= 1 / st["aspd"] and self.living():
            self.timer = 0
            self.strike()
        for e in self.living():
            if e.frozen > 0:
                e.frozen -= dt
                continue
            if e.boss and self.boss_special(e, dt):
                continue
            e.timer += dt
            if e.timer >= e.delay and self.hp > 0 and e.hp > 0:
                e.timer = 0
                self.enemy_attack(e)

    def boss_special(self, e, dt):
        """Charge, strike (one blow or a volley), recover. Returns True while the boss is busy."""
        b = e.boss
        if "ward" in b:
            return self.ice_shield(e, dt)
        if "guards" in b:
            self.call_guards(e, dt)
        if "hole" in b and self.black_hole(e, dt):
            return True
        if e.cast is None:
            e.cool += dt
            if e.cool < b["every"] * (0.75 if e.phase == 3 else 1):
                return False
            e.cast, e.struck_yet = 0.0, False
            n = random.randint(*b["hits"])
            first = b["charge"] + (b["slam"] if n == 1 else 0.15)
            e.volley = [first + i * (b["slam"] - 0.15) / max(1, n - 1) for i in range(n)]
        e.cast += dt
        while e.cast is not None and e.volley and e.cast >= e.volley[0]:
            e.volley.pop(0)
            e.struck_yet = True
            self.shake = 0.6 if b["hits"][1] == 1 else 0.2
            if self.hp > 0:
                self.enemy_attack(e, True)          # each blow rolls dodge and shield by itself
        if e.cast is None:                          # its own blow was reflected and finished it
            return True
        if e.cast >= b["charge"] + b["slam"] + 0.6:
            e.cast, e.cool, e.timer = None, 0.0, 0.0
        return True

    def ice_shield(self, e, dt):
        """Once per phase: crystals gather into a shield that soaks blows until it breaks or fades; she still attacks."""
        b = e.boss
        if e.cast is None:
            if e.phase in e.warded:
                return False
            e.cool += dt
            if e.cool < b["wait"]:
                return False
            e.warded.add(e.phase)
            e.cast = 0.0
        was = e.cast
        e.cast += dt
        if was < b["charge"] <= e.cast:
            self.shake = 0.25
            if len(self.living()) == 1 and "minions" in b:      # never leave her dome unguarded
                self.summon(list(b["minions"])[e.phase % 2:][:1], e)
            e.ice = e.ice_max = max(1.0, e.max * b.get("ice", 0.1))
        if e.cast >= b["charge"] + b["ward"]:
            self.burst(e, (190, 235, 255))
            e.cast, e.cool, e.ice = None, 0.0, 0.0
            if b.get("repeat"):
                e.warded.discard(e.phase)
        return False                                 # she keeps attacking behind the shield

    def black_hole(self, e, dt):
        """The Monarch's second trick: a few seconds untouchable while the sky goes dark."""
        h = e.boss["hole"]
        if e.cast is None:
            e.hole_t += dt
            alone = not any(a is not e for a in self.living())
            if e.hole_t < (10.0 if alone else h["every"]):
                return False
            if alone and random.random() > .65:          # guards gone: a fair chance every ten seconds
                e.hole_t = 0.0
                return False
            e.cast, e.mode = 0.0, "hole"
        if e.mode != "hole":
            return False
        e.cast += dt
        if e.cast >= h["charge"] + h["ward"]:
            self.burst(e, (205, 160, 255))
            e.cast, e.mode, e.hole_t, e.timer = None, None, 0.0, 0.0
        return True

    def call_guards(self, e, dt):
        """If any guard is left standing too long, another joins (never more than three)."""
        kinds = ["guard_thorn", "guard_ember", "guard_frost"]
        alive = [a.kind for a in self.living() if a.kind in kinds]
        e.guard_t = e.guard_t + dt if 0 < len(alive) < 3 else 0.0
        if e.guard_t >= e.boss["guards"]:
            e.guard_t = 0.0
            self.summon([random.choice([k for k in kinds if k not in alive] or kinds)], e)
            self.say("My Guards, reality itself.")

    def summon(self, kinds, boss):
        used = {a.spot for a in self.living()}
        free = [i for i in range(len(self.layout)) if i not in used][:len(kinds)]
        self.enemies = [a for a in self.enemies if a.spot not in free]
        for kind, spot in zip(kinds, free):
            a = Enemy(kind, spot, self.scaling * 0.7, self.layout)
            mod = (boss.boss or {}).get("minions", {}).get(kind)
            if mod:
                a.mods.add(mod)
            self.enemies.append(a)

    def draw(self, ui, mouse):
        """Draws onto ui.s, which is the 640x200 view while this runs."""
        s = ui.s
        s.blit(backdrop(self.region), (0, 0))
        ambient(s, self.region, pygame.time.get_ticks() / 1000)
        slide = max(0, 1 - self.t / 0.7) ** 2
        tip = None
        labels = []
        for e in sorted(self.enemies, key=lambda e: e.y):
            if e.hp <= 0 and e.fade <= 0:
                continue
            x = e.x + slide * 260 + math.sin(e.recoil * 60) * e.recoil * 30 - math.sin(e.lunge * 15.7) * 40
            y = e.y + math.sin(e.lunge * 15.7) * 12
            wind = slam = after = 0.0
            if e.boss:
                if e.cast is not None:
                    c, d = e.boss["charge"], e.boss["slam"]
                    wind = min(1, e.cast / (c * .8))
                    slam = max(0, min(1, (e.cast - c) / d))
                    after = max(0, min(1, (e.cast - c - d) / .6))
                    slam *= 1 - after
                    wind *= 1 - after
                bare = "jewel" in e.boss and (e.hp <= 0 or e.boss["jewel"] in self.taken)
                img = boss_frame(e.kind, BOSS_ART[e.kind][0], pygame.time.get_ticks() / 1000, wind, slam, e.phase,
                                 0 if bare else max(0, e.hp / e.max), e.flash > 0)
            else:
                img = enemy_sprite(e.kind, e.scale, e.flash > 0, e.hp > 0 and (e.lunge > 0 or e.timer > e.delay - .35))
            w = img.get_width() * (0.72 if e.boss and not e.boss.get("minor") else 0.85 if e.boss else 1)
            pygame.draw.ellipse(s, shade(REGIONS[self.region][3], -62), (x - w * 0.45, y - 5, w * 0.9, 10))
            art = e.d.get("art")
            if e.hp <= 0 and e.boss and art in BOSS_DEATH:
                draw_boss_death(s, art, img, x, y + 4, 1 - min(1.0, e.fade / BOSS_DEATH[art]), self.t, e.phase)
                continue
            if e.hp <= 0 and int(e.fade * 20) % 2:
                continue
            bob = 0 if e.frozen > 0 or e.boss else int(math.sin(self.t * 4 + e.x) * 1.5)
            s.blit(img, img.get_rect(midbottom=(x, y + bob + (4 if e.boss and not e.boss.get("minor") else 0))))
            if e.frozen > 0:
                pygame.draw.ellipse(s, (170, 225, 255), (x - w * 0.55, y - img.get_height() - 2, w * 1.1, img.get_height() + 6), 2)
            if e.burn_t > 0 and e.hp > 0:
                for i in range(7):
                    k = (self.t * 1.8 + i * 0.29) % 1
                    s.fill((255, 110 + int(120 * k), 40), (int(x - w * 0.4 + (i * 17) % max(1, int(w * 0.8))),
                                                           int(y - 6 - k * img.get_height()), 3, 5))
            top = y + 9 if e.boss and not e.boss.get("minor") else max(44, y - img.get_height() - 6)      # boss bars sit below the crown
            if e.hp > 0:
                for j, mod in enumerate(sorted(e.mods)):
                    mod_icon(s, int(x) - (len(e.mods) - 1) * 8 + j * 16, int(top) - 9, mod)
                bw = 70 if "boss" in e.d else 44
                ui.bar((x - bw // 2, top, bw, 4), e.hp / e.max, (225, 75, 75))
                if e.d.get("ai") == "heavy" and not e.boss and e.timer > e.delay - 1.2:
                    ui.bar((x - bw // 2, top + 6, bw, 2), (e.timer - e.delay + 1.2) / 1.2, (255, 160, 40))
                    labels.append(("SMASH!", (x, top - (23 if e.mods else 8)), (255, 150, 50)))
                if e.cast is not None and (e.mode == "hole" or "ward" in e.boss):
                    h_ = e.boss.get("hole", e.boss)
                    c, w_ = h_["charge"], h_["ward"]
                    left = e.cast / c if e.cast < c else 1 - (e.cast - c) / w_
                    ui.bar((x - bw // 2, top + 6, bw, 3), max(0, min(1, left)), (170, 230, 255))
                    labels.append(("BLACK HOLE!" if e.mode == "hole" else e.boss["special"] + "!",
                                   (x, top - 8 if e.boss.get("minor") else top + 14), (190, 235, 255)))
                elif e.cast is not None and not e.struck_yet:
                    total = e.boss["charge"] + (e.boss["slam"] if e.boss["hits"][1] == 1 else 0)
                    ui.bar((x - bw // 2, top + 6, bw, 3), min(1, e.cast / total), (255, 120, 40))
                    labels.append((e.boss["special"] + "!", (x, top - 8 if e.boss.get("minor") else top + 14), (255, 160, 60)))
                if e.healer:
                    pygame.draw.rect(s, (110, 240, 130), (x + bw // 2 + 4, top + 1, 7, 3))
                    pygame.draw.rect(s, (110, 240, 130), (x + bw // 2 + 6, top - 1, 3, 7))
                if e is self.target:
                    ax, ay = x - bw // 2 - 9, top + 2 + math.sin(self.t * 8) * 2
                    pygame.draw.polygon(s, (255, 230, 80), [(ax - 5, ay - 6), (ax + 5, ay), (ax - 5, ay + 6)])
                if e.rect().collidepoint(mouse):
                    tip = [e.d["name"], f"HP {max(0, e.hp)}/{e.max}", f'"{LORE[e.kind]}"'] + e.traits() + ["Click to target"]
        hx = self.HERO[0] - slide * 220 + math.sin(self.lunge * 15.7) * 55
        hy = self.HERO[1] - math.sin(self.lunge * 15.7) * 16
        cast = self.cast_fx
        pygame.draw.ellipse(s, shade(REGIONS[self.region][3], -62), (hx - 36, hy - 8, 72, 13))
        img = hero_sprite(self.hero.look, self.hero.gear, 4, self.flash > 0)
        if cast:
            hx, hy = cast_under(s, cast, hx, hy, img)
        if self.shield >= 1:                             # the shield stands behind him
            draw_bubble(s, int(hx) + 22, int(hy) + 2, self.shield / self.st["shield"],
                        pygame.time.get_ticks() / 1000, self.ripples)
        s.blit(img, img.get_rect(midbottom=(hx, hy + int(math.sin(self.t * 3) * 1.5))))
        for gx, gy, _, _, life, size in self.glass:      # shattered shield pieces
            col = (235, 250, 255) if int(life * 18) % 2 else (110, 190, 255)
            pygame.draw.polygon(s, col, [(gx, gy - size), (gx + size * 0.7, gy + size * 0.5), (gx - size * 0.6, gy + 1)])
        if self.burn_t > 0:                              # embers while burning
            for i in range(6):
                k = (self.t * 1.6 + i * 0.37) % 1
                s.fill((255, 120 + int(100 * k), 40), (int(hx) - 30 + (i * 23) % 60, int(hy - 15 - k * 70), 3, 4))
        ill = [m for m, t in (("poison", self.poison_t), ("burn", self.burn_t)) if t > 0]
        for j, mod in enumerate(ill):         # your own ailments sit above your head
            ix, iy = int(hx) - (len(ill) - 1) * 8 + j * 16, int(hy) - 120
            mod_icon(s, ix, iy, mod)
            if abs(mouse[0] - ix) < 8 and abs(mouse[1] - iy) < 8:
                tip = [MODS[mod][0], AILMENTS[mod]]
        if self.crystal > 0:
            draw_crystal(s, int(hx), int(hy) - 55, self.crystal, pygame.time.get_ticks() / 1000)
        for kind, fx, fy, age, n, rarity in self.fx:
            if age >= 0:
                draw_slash(s, kind, fx, fy, age / SLASH_TIME, n, rarity)
        for p in self.parts:
            pygame.draw.rect(s, p[5], (int(p[0]), int(p[1]), 3, 3))
        if cast:
            cast_over(s, cast, hx, hy)
        for e in sorted(self.living(), key=lambda a: a.mode != "hole"):    # the darkness goes down first
            if e.cast is None:
                continue
            b = e.boss
            if e.mode == "hole" or "ward" in b:
                h_ = b.get("hole", b)
                c = h_["charge"]
                gather, left = min(1, e.cast / c), max(0, 1 - (e.cast - c) / h_["ward"])
                if e.mode == "hole":
                    draw_black_hole(s, e.x, e.y, gather, e.immune(), left)
                else:
                    small = (46, 48) if b.get("minor") else (68, 70)
                    draw_ice_dome(s, e.x, e.y, gather, e.ice > 0, max(0.1, e.ice / e.ice_max) if e.ice > 0 else left, *small)
                continue
            c, d = b["charge"], b["slam"]
            after = max(0, min(1, (e.cast - c - d) / .6))
            k, hit = min(1, e.cast / c), max(0, min(1, (e.cast - c) / d))
            fx = b.get("fx") or {"thornlord": "roots", "tyrant": "flame"}[e.kind]
            if fx == "flame":
                draw_flame(s, hx, self.HERO[1], e.x, e.y, k, hit, after,
                           (e.x - 6, e.y - 50) if b.get("minor") else
                           (e.x - 10, e.y - 74) if e.kind.startswith("warden") else None)
            else:
                {"roots": draw_root_attack, "beam": draw_beam}[fx](s, hx, self.HERO[1], e.x, e.y, k, hit, after)
        busy = [(f[0], f[1]) for f in self.floats]
        for msg, pos, color in labels:        # warnings give way to damage numbers
            if not any(abs(bx - pos[0]) < 40 and abs(by - pos[1]) < 13 for bx, by in busy):
                ui.text(msg, pos, color, 17, "center")
        for f in self.floats if not self.over else []:
            ui.text(f[2], (f[0], f[1]), f[3], f[4], "center")
        if self.wave == 0 and self.t < STORY_TIME and not self.over:   # a word about the place as the fight opens
            lines = ui.wrap(self.story or place_text(self.node, self.hero), 316, 15)
            ui.panel((196, 4, 336, len(lines) * 12 + 10), (30, 24, 46))
            for i, line in enumerate(lines):
                ui.text(line, (364, 15 + i * 12), (215, 205, 240), 15, "center", 326)
            story_h = len(lines) * 12 + 14
        else:
            story_h = 0
        if self.speech_t > 0:
            ui.panel((196, 4 + story_h, 336, 19), self.speech_tint)
            ui.text(self.speech, (364, 13 + story_h), (255, 244, 220), 15, "center", 324)
        ui.panel((4, 4, 180, 58 if self.st["shield"] else 42), (30, 24, 46))
        ui.text(f"{self.name}  -  Wave {self.wave + 1}/{len(self.waves)}", (11, 10), (255, 225, 140), 15)
        ui.text(f"HP {max(0, round(self.hp))}/{self.st['life']}", (11, 23), size=15)
        ui.bar((11, 36, 166, 5), self.hp / self.st["life"], (90, 210, 100))
        if self.st["shield"]:
            ui.text(f"Shield {round(self.shield)}", (11, 44), (130, 210, 255), 14)
            ui.bar((80, 47, 97, 4), self.shield / self.st["shield"], (110, 200, 255))
        if self.t < 0.45:  # screen wipe
            k = 1 - self.t / 0.45
            for i in range(10):
                pygame.draw.rect(s, (14, 10, 24), (0 if i % 2 else W - W * k, i * 20, W * k + 1, 20))
        return tip


# ===================== GAME =====================
TABS = [("map", "Map"), ("attr", "Stats"), ("skill", "Skills"), ("forge", "Forge"), ("settings", "Options")]
BIND_NAMES = {"map": "Map", "attr": "Stats", "skill": "Skills", "forge": "Forge", "settings": "Options",
              "scrap": "Sell / scrap", "equip": "Equip", "auto": "Auto replay", "next": "Auto next", "achv": "Achievements",
              "best": "Bestiary", "coll": "Collection"}
DEFAULT_BINDS = {"map": pygame.K_m, "attr": pygame.K_a, "skill": pygame.K_k, "forge": pygame.K_f,
                 "settings": pygame.K_o, "scrap": pygame.K_s, "equip": pygame.K_e, "auto": pygame.K_r, "next": pygame.K_n,
                 "achv": pygame.K_c, "best": pygame.K_b, "coll": pygame.K_l}      # A already opens Stats, so achievements take C
CREATOR_BINDS = {"map": pygame.K_a, "attr": pygame.K_s, "skill": pygame.K_d, "forge": pygame.K_f, "settings": pygame.K_o,
                 "scrap": pygame.K_w, "equip": pygame.K_e, "auto": pygame.K_r, "next": pygame.K_t,
                 "achv": pygame.K_q, "best": pygame.K_b, "coll": pygame.K_c}
PRESETS = {"Default": DEFAULT_BINDS, "Creator": CREATOR_BINDS}
FIXED_KEYS = "u1234567"    # unequip and the number keys keep their jobs
NUMBER_KEYS = [pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6, pygame.K_7]


def make_logo():
    """The Shellbound logo, drawn with primitives (no image decoding, so it works in the browser build)."""
    w, h = 279, 152
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.circle(s, (72, 224, 176), (w // 2, h), 139)             # dome, flat edge at the bottom
    pygame.draw.circle(s, (0, 0, 0, 0), (100, h), 62)                   # two overlapping cut-outs make a cloud
    pygame.draw.circle(s, (0, 0, 0, 0), (170, h - 24), 40)
    return pygame.transform.smoothscale(s, (28, max(1, round(28 * h / w))))


class Game:
    def __init__(self, screen):
        self.ui = UI(screen)
        data = Storage.read()
        self.beaten = isinstance(data, dict) and bool(data.get("beaten"))
        self.konami = isinstance(data, dict) and bool(data.get("konami"))      # the title-screen code, kept across new games
        self.kbuf = []
        self.saved = data if isinstance(data, dict) and isinstance(data.get("hero"), dict) else None
        draft = data.get("draft") if isinstance(data, dict) else None
        self.draft = {k: (draft.get(k, 0) % len(v) if isinstance(draft.get(k, 0), int) else 0) for k, v in LOOK_OPTIONS.items()} \
            if isinstance(draft, dict) else None                       # a character designed but never begun
        self.brightness = (self.saved or {}).get("brightness", 1.0)
        if not isinstance(self.brightness, (int, float)):
            self.brightness = 1.0
        if self.saved and "ending" in self.saved["hero"].get("seen", ()):
            self.beaten = True
        if self.saved:                      # repair once, so every screen can trust it
            self.saved = {**self.saved, "hero": Hero.from_data(self.saved["hero"]).to_data()}
        self.hero = Hero()
        self.state, self.tab, self.battle = "title", "map", None
        self.sel = None            # pinned item
        self.hovered = None        # item under the mouse this frame
        self.node = None           # selected map node
        self.cursor, self.frontier = 0, None     # keyboard-highlighted node
        self.cam, self.cam_to, self.drag = 0.0, 0.0, None
        self.popup, self.popup_t = "", 0
        self.confirm = None
        self.celebrate, self.celebrate_t = None, 0.0
        self.reveal, self.reveal_t = None, 0.0     # region waiting to be uncovered
        self.t, self.fade, self.dt = 0.0, 1.0, 0.0
        self.save_t, self.save_note, self.wipe_armed = 0.0, "Not saved yet this session.", False
        self.hold = 0.0
        self.scene, self.line, self.typed_t, self.then = None, 0, 0.0, None
        self.binding, self.controls = None, False
        self.show_armor = False
        self.toasts, self.toast_t, self.achv_t, self.achv_open = [], 0.0, 0.0, False
        self.bestiary_open = self.collection_open = False
        self.best_sel = self.best_row = 0
        self.editing, self.edit_look = False, None
        self.claim_hold = 0.0
        self.auto, self.auto_t = False, 0.0       # replay the level after every win or loss
        self.binds = dict(DEFAULT_BINDS)
        stored = (self.saved or {}).get("binds")
        if isinstance(stored, dict):
            self.binds.update({k: v for k, v in stored.items() if k in DEFAULT_BINDS and isinstance(v, int)})
        self.preset = (self.saved or {}).get("preset")
        if self.preset not in ("Default", "Creator", "Custom"):
            self.preset = next((n for n, p in PRESETS.items() if p == self.binds), "Custom")
        self.preset_open, self.ctl_row = False, 0
        self.admin, self.typed = False, ""      # test mode never touches the real save
        self.pan, self.grab = [0.0, 0.0], None
        self.mzoom, self.szoom, self.zhud, self.zmouse = 1.0, 1.0, None, (0, 0)     # map and skill-tree zoom

    def say(self, msg, secs=2.0):
        self.popup, self.popup_t = msg, secs

    def save(self):
        """Safe to call any time; does nothing before a hero exists."""
        if self.admin:
            self.save_note = "Admin test mode: nothing is saved."
            return
        if self.state not in ("play", "ending", "cutscene"):
            return
        self.beaten = self.beaten or "ending" in self.hero.seen
        data = {"version": SAVE_VERSION, "hero": self.hero.to_data(), "brightness": self.brightness, "binds": self.binds, "preset": self.preset,
                "beaten": self.beaten, "konami": self.konami}
        if Storage.write(data):
            self.saved = data
            self.save_note = "Progress saved."
        else:
            self.save_note = "SAVE FAILED - check disk or browser storage."
        self.save_t = 0

    def flags(self):
        return {**({"beaten": True} if self.beaten else {}), **({"konami": True} if self.konami else {})}

    def reset_game(self):
        self.auto = False
        """Erases the save and every bit of run state, then returns to the title."""
        if not self.admin:                     # leaving test mode keeps the real save
            Storage.write(self.flags() or None)
            self.saved = None
        self.admin = False
        self.hero, self.battle = Hero(), None
        self.cursor, self.frontier = 0, None
        self.open_tab("map")
        self.cam, self.cam_to, self.celebrate, self.reveal = 0.0, 0.0, None, None
        self.save_note = "Not saved yet this session."
        self.popup, self.popup_t = "", 0
        self.go("title")

    def go(self, state):
        self.state, self.sel, self.fade = state, None, 1.0
        if state == "ending":
            self.end0, self.end_s0 = self.t, None

    def open_tab(self, tab):
        came_from = self.tab
        self.tab, self.node = tab, None
        self.pan, self.grab, self.confirm = [0.0, 0.0], None, None
        self.binding, self.controls, self.preset_open = None, False, False
        self.achv_open = self.bestiary_open = self.collection_open = False        # overlays never outlive the tab they were opened on
        if tab == "map" and self.battle and self.battle.over and not (self.auto and came_from != "map"):
            self.battle = None                     # (with auto on, coming back keeps the result so it carries on)

    def palace_spec(self, floor):
        pool = ["golem", "scorpion", "cultist", "imp", "magma", "hound", "yeti", "witch", "crystal", "wisp", "snow", "beetle",
                "knight", "seraph", "treant", "ogre", "shroom", "shaman"]
        waves = []
        for w in range(3):
            wave = random.sample(pool, min(5, 3 + floor // 10 + (w == 2)))
            for mod in random.sample(["+burn", "+poison", "+rimed"], 0 if floor < 3 else 1 if floor < 8 else 2):
                wave.append(mod)
            waves.append(wave)
        if floor % 5 == 0:
            waves = waves[:1] + [[("warden_thorn", "warden_ember", "warden_frost")[(floor // 5 - 1) % 3]]]
            if floor % 10 == 0:
                waves.append(["monarch", "guard_thorn", "guard_ember", "guard_frost"])
        lines = ["A new floor opens beneath the old.", "The Palace remembers every step you took.", "Hollow stone, hollow halls. Something waits above.",
                 "The deeper you climb, the hungrier it gets."]
        return {"mode": "palace", "floor": floor, "name": f"Hollow Palace - Floor {floor}", "scaling": 150 * 1.07 ** (floor - 1),
                "ilvl": 22 + min(23, floor // 2), "waves": waves, "story": f"Floor {floor}. " + lines[floor % 4]}

    def rush_spec(self):
        waves = [["thornlord:poison"], ["tyrant:burn"], ["queen:rimed", "witch:poison", "wisp:burn"], ["warden_thorn"], ["warden_ember"],
                 ["warden_frost"], ["monarch", "guard_thorn", "guard_ember", "guard_frost"]]
        return {"mode": "rush", "name": "Boss Rush", "scaling": 150, "scales": [150, 170, 190, 200, 205, 210, 230], "ilvl": 36,
                "waves": waves, "heal": .5, "story": "Seven bosses, one after another. You recover half your health between fights."}

    def trial_spec(self):
        return {"mode": "trial", "name": "Timed Trial", "scaling": 330, "ilvl": 40, "waves": [["thornlord", "tyrant", "queen", "monarch"]],
                "heal": 0, "story": "The Thorn Lord, Ember Tyrant, Frost Queen and Hollow Monarch, all at once and stronger. The clock stops when they fall or you do."}

    def start_special(self, mode, floor=1):
        spec = self.palace_spec(floor) if mode == "palace" else self.trial_spec() if mode == "trial" else self.rush_spec()
        self.special = (mode, floor)
        self.battle = Battle(self.hero, HOLE_NODE, spec)
        self.tab, self.node, self.fade = "map", None, 0.6

    def hub_panel(self, keys):
        ui, h = self.ui, self.hero
        s = ui.s
        veil = _cache.get("dim") or _cache.setdefault("dim", pygame.Surface((W, VIEW.h)))
        veil.set_alpha(150)
        s.blit(veil, (0, 0))
        r = pygame.Rect(36, 8, 568, 184)
        ui.panel(r, (14, 10, 26))
        ui.text("THE BLACK HOLE", (320, 20), (255, 200, 120), 22, "center")
        ui.text("Extra game modes. Step in, play for a while, and come back whenever you like.", (320, 38), (190, 180, 215), 15, "center")
        c = h.counts
        floor, rush_t, trial_t = c.get("palace", 0), c.get("rush_time"), c.get("trial_time")
        mmss = lambda v: f"{int(v // 60)}:{v % 60:04.1f}" if v else "--"
        cards = [("Hollow Palace", ["Endless floors,", "each harder than the last.", f"Best floor: {floor}", "Mythical and Holy loot deeper in."], "palace", 1),
                 ("Boss Rush", ["Seven bosses back to back.", "Half health back between fights.", f"Best: {mmss(rush_t)}", f"Clears: {c.get('rush_clears', 0)}"], "rush", 10),
                 ("Timed Trial", ["Three wardens and the Monarch", "at once, much stronger.", "The clock runs until one side falls.", f"Fastest: {mmss(trial_t)}"], "trial", 25),
                 ("???", ["Something is coming."], "tbd", 50)]
        for i, (title, lines, mode, need) in enumerate(cards):
            x = r.x + 10 + i * 138
            open_ = h.level >= need and mode != "tbd"
            box_ = pygame.Rect(x, 56, 130, 104)
            ui.panel(box_, (34, 26, 52) if open_ else (22, 18, 34))
            ui.text(title if h.level >= need else "???", (x + 65, 62), (255, 220, 120) if open_ else (120, 112, 140), 17, "center")
            if h.level < need:
                lines = ["Locked.", f"Reach level {need}."]
            for j, line in enumerate(lines):
                ui.text(line, (x + 65, 80 + j * 11), (210, 200, 230) if open_ else (110, 104, 128), 14, "center", 124)
            if open_:
                if ui.button((x + 25, 138, 80, 18), "Enter") or (pygame.K_1 + i) in keys:
                    self.start_special(mode)
                    return
            else:
                pygame.draw.rect(s, (60, 54, 74), (x + 56, 138, 18, 12))
                pygame.draw.arc(s, (60, 54, 74), (x + 58, 131, 14, 14), 0, math.pi, 2)
        if ui.button((r.centerx - 40, 166, 80, 20), "Close [Esc]") or pygame.K_ESCAPE in keys:
            self.node = None

    def special_results(self, b, keys):
        ui = self.ui
        won, c = b.over == "VICTORY", self.hero.counts
        ui.panel((170, 30, 300, 136))
        ui.text(b.over, (320, 50), (255, 220, 90) if won else (240, 100, 100), 34, "center")
        if b.mode == "palace":
            ui.text(f"Floor {b.floor} cleared" if won else f"Fell on floor {b.floor}", (320, 76), anchor="center")
            ui.text(f"Best floor: {c.get('palace', 0)}    XP +{b.xp}    Drops: {len(b.loot)}", (320, 92), (200, 190, 215), 16, "center")
            primary = "Next floor [Space]" if won else "New run [Space]"
        else:
            trial = b.mode == "trial"
            t = c.get("trial_time" if trial else "rush_time")
            took = f"{int(b.fight_t // 60)}:{b.fight_t % 60:04.1f}"
            ui.text(f"Cleared in {took}" if won else f"Fell after {took}" if trial else f"Fell at boss {b.wave + 1} of {len(b.waves)}", (320, 76), anchor="center")
            ui.text((f"Best: {int(t // 60)}:{t % 60:04.1f}    " if t else "") + f"XP +{b.xp}    Drops: {len(b.loot)}", (320, 92), (200, 190, 215), 16, "center")
            primary = "Again [Space]"
        if b.ups:
            ui.text(f"LEVEL UP!  +{b.ups * POINTS_PER_LEVEL} attribute points", (320, 110), (140, 220, 255), anchor="center")

        def go():
            mode, floor = self.special
            self.start_special(mode, floor + 1 if (won and mode == "palace") else 1 if mode == "palace" else 1)

        if self.auto and self.celebrate is None and (self.auto == 2 and won or self.auto == 1):
            self.auto_t += self.dt
            ui.text(f"Auto in {max(0, math.ceil(1.8 - self.auto_t))}...", (320, 160), (150, 210, 255), 15, "center")
            if self.auto_t >= 1.8:
                self.auto_t = 0.0
                go()
                return
        if self.celebrate is not None:
            return
        if ui.button((190, 132, 130, 22), primary) or pygame.K_SPACE in keys:
            go()
        elif ui.button((340, 132, 110, 22), "Leave [Esc]") or pygame.K_ESCAPE in keys:
            self.battle = None
            self.set_auto(False)
            self.node = self.cursor = HOLE_NODE

    def start_battle(self, node):
        if node == HOLE_NODE:
            self.node = node
            return
        if node == FIRST_SKY and "ascension" not in self.hero.seen:
            self.play_scene("ascension", node)
            return
        self.hero.peak = max(self.hero.peak, NODES[node][4])
        self.battle = Battle(self.hero, node)
        self.tab, self.node, self.fade = "map", None, 0.6

    # ---------- cutscenes ----------
    def play_scene(self, name, then=None):
        """Shows a cutscene once; `then` is a battle node to start afterwards."""
        self.hero.seen.add(name)
        self.scene, self.line, self.typed_t, self.then = name, 0, 0.0, then
        INTRO_STEP[:] = [0, 0.0]
        self.battle, self.node = None, None
        self.go("cutscene")

    def end_scene(self):
        self.go("play")
        self.open_tab("map")
        if self.then is not None:
            self.start_battle(self.then)
        elif self.scene == "intro":
            self.say(INTRO[0], 4.0)
        self.save()

    def cutscene(self, keys):
        ui = self.ui
        region, picture, lines = CUTSCENES[self.scene]
        speaker, text = lines[self.line]
        self.typed_t += self.dt
        INTRO_STEP[1] += self.dt
        shown = int(self.typed_t * SCENE_SPEED)
        draw_scene(ui.s, region, picture, speaker, self.t, self.line / max(1, len(lines) - 1), self.hero, self.line, self.typed_t,
                   self.scene in ("shard0", "shard1", "shard2"))
        ui.panel((8, 246, 624, 106), (24, 18, 40))
        ui.panel((18, 256, 88, 86), (44, 34, 66))
        draw_portrait(ui.s, pygame.Rect(20, 258, 84, 82), speaker, self.t, self.hero, self.scene in ("shard0", "shard1", "shard2"))
        ui.text(speaker if speaker != "You" else "You, the seeker", (120, 258), SPEAKERS[speaker], 22)
        left = shown
        for i, line in enumerate(ui.wrap(text, 490, 21)):
            ui.text(line[:max(0, left)], (120, 282 + i * 18), (240, 234, 250), 21)
            left -= len(line) + 1
        done = shown >= len(text)
        if done and int(self.t * 3) % 2:
            ui.text("Space or click >", (620, 340), (180, 170, 210), 15, "bottomright")
        click = ui.click
        if ui.button((560, 8, 72, 18), "Skip [Tab]", size=15) or pygame.K_TAB in keys:
            self.end_scene()
        elif click or keys & {pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER}:
            if self.scene == "intro" and self.line == 3 and INTRO_STEP[0] < 2:      # one click per shard: green, orange, blue
                INTRO_STEP[:] = [INTRO_STEP[0] + 1, 0.0]
            elif not done:
                self.typed_t = len(text) / SCENE_SPEED + 1
            elif self.line + 1 < len(lines):
                self.line, self.typed_t = self.line + 1, 0.0
            else:
                self.end_scene()

    # ---------- achievements ----------
    def tally(self, b):
        c = self.hero.counts
        if b.over == "VICTORY":
            c["wins"] = c.get("wins", 0) + 1
            if self.auto:
                c["auto_wins"] = c.get("auto_wins", 0) + 1
            if b.hp < b.st["life"] * 0.1:
                c["close"] = c.get("close", 0) + 1
            if b.node == FINAL_NODE and b.fight_t < 10:
                c["swift"] = 1
        elif b.over == "DEFEAT":
            c["deaths"] = c.get("deaths", 0) + 1

    def grant_secrets(self):
        h = self.hero
        if self.admin or not h:
            return
        if self.konami and "nes" not in h.seen:
            h.seen.add("nes")
            h.give(nes_ring())
            self.toasts.append(("NES Controller Ring", "Added to your loot!"))
            self.save()
        for (opt, name), cond in COSMETIC_LOCK.items():
            if name in BOSS_LOOKS and cond(h) and "cos:" + name not in h.seen:
                h.seen.add("cos:" + name)
                self.toasts.append((name, "New look unlocked!"))
                self.save()

    def check_achievements(self):
        h = self.hero
        if self.admin or not h:
            return
        others = all(a[0] in h.achv for a in ACHIEVEMENTS if a[0] != "swift" and a[0] not in HIDDEN_ACH)
        for aid, name, _, stat, goal, reward in ACHIEVEMENTS:
            if aid == "swift" and not others:
                h.counts.pop("swift", None)             # a fast kill only counts once everything else is earned
            if aid not in h.achv and achv_value(h, stat) >= goal:
                h.achv.add(aid)
                kind, n = reward
                if kind == "gear":
                    for slot, item in admin_gear().items():
                        if slot != "relic":                 # the Triune Crown stays the best relic
                            h.give(item)
                elif kind == "points":
                    h.points += n
                elif kind == "skill":
                    h.skill_points += n
                else:
                    h.scrap_bar += n
                self.toasts.append((name, reward_text(reward)))
                self.save()

    def toast(self):
        """A small banner at the foot of the view that slides up for each new achievement."""
        if not self.toasts:
            return
        ui = self.ui
        self.toast_t += self.dt
        name, text = self.toasts[0]
        k = min(1, self.toast_t / 0.3, (3.6 - self.toast_t) / 0.3)
        y = int(222 - 30 * max(0, k))
        ui.s.set_clip(VIEW)
        ui.panel((200, y, 240, 28), (44, 34, 20))
        ui.text("ACHIEVEMENT", (210, y + 4), (255, 215, 100), 13)
        ui.text(name, (210, y + 14), (255, 245, 210), 15)
        ui.text(text, (432, y + 14), (150, 230, 150), 15, "topright")
        ui.s.set_clip(None)
        if self.toast_t >= 3.6:
            self.toasts.pop(0)
            self.toast_t = 0.0

    def achievements_view(self, keys):
        ui, h = self.ui, self.hero
        ui.s.fill((22, 18, 36))
        ui.panel((40, 2, 560, 196))
        core = all(x[0] in h.achv for x in ACHIEVEMENTS if x[0] != "swift" and x[0] not in HIDDEN_ACH)
        shown = [a for a in ACHIEVEMENTS if (a[0] == "swift" and core) or (a[0] in HIDDEN_ACH and a[0] in h.achv)
                 or (a[0] != "swift" and a[0] not in HIDDEN_ACH)]
        rows = (len(shown) + 5) // 6
        self.ach_row = max(0, min(max(0, rows - 3), getattr(self, "ach_row", 0) - ui.wheel))
        ui.text(f"ACHIEVEMENTS  {len(h.achv)}/{len(shown)}", (320, 14), (255, 220, 120), 20, "center")
        scrollbar(ui.s, 595, 30, 139, self.ach_row, 3, rows)
        for i, (aid, name, desc, stat, goal, reward) in enumerate(shown):
            row = i // 6 - self.ach_row
            if not 0 <= row < 3:
                continue
            r = pygame.Rect(53 + (i % 6) * 90, 30 + row * 48, 84, 43)
            done = aid in h.achv
            hot = ui.over(r)
            ui.panel(r, (40, 52, 40) if done else (30, 26, 44), (120, 200, 120) if done else (240, 210, 120) if hot else (190, 150, 80))
            if done:
                ui.text(name, (r.centerx, r.y + 4), (170, 240, 170), 14, "midtop", r.w - 6)
                ui.text("done", (r.centerx, r.y + 18), (120, 190, 120), 13, "midtop")
            else:                                     # a padlock keeps the secret
                pygame.draw.arc(ui.s, (150, 145, 170), (r.centerx - 5, r.y + 4, 10, 12), 0, math.pi, 2)
                pygame.draw.rect(ui.s, (150, 145, 170), (r.centerx - 7, r.y + 11, 14, 10), border_radius=2)
                pygame.draw.rect(ui.s, (40, 36, 56), (r.centerx - 1, r.y + 14, 2, 4))
            ui.text("Prismatic gear" if reward[0] == "gear" else f"+{reward[1]} " + {"points": "stat pts", "skill": "skill pts", "scrap": "scrap"}[reward[0]], (r.centerx, r.bottom - 14),
                    (255, 215, 100) if not done else (150, 210, 150), 13, "midtop", r.w - 4)
            if hot:
                ui.tip = ([name, desc, "Reward: " + reward_text(reward)] if done
                          else ["???", ACH_HINTS[aid], "Reward: " + reward_text(reward)])
        if ui.button((270, 177, 100, 18), "Back [Esc]", size=15) or pygame.K_ESCAPE in keys:
            self.achv_open = False

    # ---------- auto replay ----------
    def set_auto(self, on):
        on = int(on)                               # 0 off, 1 retry the level, 2 advance after wins
        if on != self.auto:
            self.say(("Auto replay OFF", "Auto retry ON", "Auto next ON")[on], 1.5)
        self.auto, self.auto_t = on, 0.0

    def auto_button(self, rect):
        label = f"Auto {('OFF', 'Retry', 'Next')[self.auto]}" + (f" [{self.key_name('auto')}/{self.key_name('next')}]" if rect[2] > 110 else "")
        if self.ui.button(rect, label, active=bool(self.auto), size=14 if rect[2] < 110 else 15):
            self.set_auto((self.auto + 1) % 3)
        if self.ui.over(rect):
            self.ui.tip = ["Auto replay: click to cycle", "Retry: replay the level after every fight.",
                           "Next: advance after a win, stop after a loss."]

    # ---------- keybinds ----------
    def key_name(self, action):
        return pygame.key.name(self.binds[action]).upper()

    def capture(self, keys):
        """Waiting for a new key: swallow this frame's presses and bind the first usable one."""
        for key in keys:
            if key == pygame.K_ESCAPE:
                self.binding = None
                break
            name = pygame.key.name(key)
            if len(name) != 1 or name in FIXED_KEYS:
                self.say("Pick a letter or symbol (not U or 1-7).", 2.0)
                continue
            for other, used in self.binds.items():     # two actions never share a key: swap them
                if used == key:
                    self.binds[other] = self.binds[self.binding]
            self.binds[self.binding] = key
            self.binding, self.preset = None, "Custom"
            self.save()
            break
        return set()

    def controls_view(self, keys):
        ui = self.ui
        ui.s.fill((22, 18, 36))
        ui.panel((90, 4, 460, 192))
        ui.text("CONTROLS", (106, 10), (255, 220, 120), 22)
        names = list(BIND_NAMES.items())
        vis = 5
        self.ctl_row = max(0, min(len(names) - vis, self.ctl_row - ui.wheel + ((pygame.K_DOWN in keys) - (pygame.K_UP in keys))))
        drop = pygame.Rect(390, 8, 140, 20)
        ui.text("Layout", (384, 12), (190, 180, 215), 16, "topright")
        for i in range(vis):
            action, name = names[self.ctl_row + i]
            x, y = 130, 34 + i * 26
            ui.text(name, (x, y + 6), size=17)
            waiting = self.binding == action
            if ui.button((x + 180, y, 110, 21), "Press a key" if waiting else self.key_name(action), active=waiting, size=15) and not self.preset_open:
                self.binding = None if waiting else action
        scrollbar(ui.s, 535, 34, vis * 26 - 5, self.ctl_row, vis, len(names))
        ui.text("Click a key, then press the new one. Esc cancels.", (320, 167), (180, 170, 200), 15, "center")
        if ui.button((240, 176, 160, 18), "Back [Esc]", size=15) or (pygame.K_ESCAPE in keys and not self.preset_open):
            self.controls, self.binding = False, None
        if pygame.K_ESCAPE in keys:
            self.preset_open = False
        if ui.button(drop, f"{self.preset}  v", size=15):
            self.preset_open = not self.preset_open
        if self.preset_open:                                   # drawn last so it sits over the list
            for i, name in enumerate(("Default", "Creator", "Custom")):
                if ui.button((drop.x, drop.bottom + 2 + i * 22, drop.w, 20), name, active=name == self.preset, size=15):
                    self.preset_open = False
                    if name in PRESETS:
                        self.binds, self.binding = dict(PRESETS[name]), None
                    self.preset = name              # Custom on its own changes nothing: the keys stay as they were
                    self.save()

    # ---------- item actions ----------
    def gear_changed(self):
        if self.battle and not self.battle.over:
            self.battle.refresh()
        self.save()

    def do_equip(self, item):
        if item in self.hero.bag:
            self.hero.equip(item)
            self.sel = None
            self.gear_changed()

    def do_unequip(self, item):
        if item and self.hero.gear[item["slot"]] is item:
            self.hero.unequip(item["slot"])
            self.sel = None
            self.gear_changed()

    def do_scrap(self, item):
        if item not in self.hero.bag:
            return
        verdict = self.hero.compare(item)[1]
        if verdict in ("BETTER", "MIXED") and self.confirm is not item:      # worse or same scraps at once
            self.confirm = item
            self.say(f"This looks {verdict.lower()} than what you wear. Press scrap again to sell.", 2.5)
            return
        was_ready = self.hero.forge_ready()
        value = self.hero.scrap(item)
        self.sel = self.confirm = None
        if self.hero.forge_ready() and not was_ready:
            self.say(f"Forge is full! Open the Forge [{self.key_name('forge')}] to claim your reward.", 3.0)
        else:
            self.say(f"+{value} scrap", 0.8)
        self.save()

    # ---------- screens ----------
    def title(self, keys):
        ui, s = self.ui, self.ui.s
        draw_title_scene(s, self.t, (self.saved or {}).get("hero") or ({"look": self.draft} if self.draft else None))
        self.typed = (self.typed + "".join(chr(k) for k in keys if pygame.K_a <= k <= pygame.K_z))[-len(ADMIN_CODE):]
        for k in sorted(keys):                                  # the one other title code: up up down down left right left right b a
            if k in KONAMI:
                self.kbuf = (self.kbuf + [k])[-len(KONAMI):]
        if self.kbuf == KONAMI and not self.konami:
            self.konami, self.kbuf = True, []
            data = {**self.saved, "konami": True} if self.saved else {**({"draft": self.draft} if self.draft else {}), **self.flags()}
            if Storage.write(data) and self.saved:
                self.saved = data
            self.say("Code accepted. Something small and gray is waiting in your loot.", 4.0)
        if self.typed == ADMIN_CODE:
            self.typed, self.admin, self.wipe_armed = "", True, False
            self.hero = admin_hero((self.saved or {}).get("hero", {}).get("look"))
            self.tab, self.battle, self.celebrate, self.reveal = "map", None, None, None
            self.cursor, self.frontier = 0, None
            self.cam = self.cam_to = 0.0
            self.go("play")
            self.say("Admin gear on. Nothing will be saved.", 3.5)
            self.play_scene("intro")
            return
        self.admin = False
        link = pygame.Rect(6, 337, 160, 16)
        hot = link.collidepoint(ui.mouse)
        logo = _cache.get("logo") or _cache.setdefault("logo", make_logo())
        ui.s.blit(logo, (8, 351 - logo.get_height()))
        ui.text("Shellbound Studio", (40, 339), (255, 235, 170) if hot else (190, 180, 215), 14)
        if hot:
            pygame.draw.line(ui.s, (255, 235, 170), (40, 351), (142, 351))
            if ui.click:
                open_url("https://html-url-3af007.netlify.app/")
                ui.click = False
        if not self.saved:
            if ui.button((250, 226, 140, 28), "Begin Quest [Enter]") or pygame.K_RETURN in keys:
                self.hero = Hero()
                if self.draft:
                    self.hero.look = dict(self.draft)
                self.go("create")
            return
        data = self.saved["hero"]
        ui.panel((228, 276, 184, 18), (30, 24, 46))
        ui.text(f"Level {data.get('level', 1)}   -   Crown shards {len(data.get('shards', []))}/3",
                (320, 285), (255, 225, 140), 15, "center", 176)
        if ui.button((250, 212, 140, 28), "Continue [Enter]") or pygame.K_RETURN in keys:
            self.hero = Hero.from_data(self.saved["hero"])
            self.tab, self.battle = "map", None
            self.go("play")
        elif ui.button((250, 246, 140, 22), "Erase save?" if self.wipe_armed else "New Game"):
            if self.wipe_armed:
                self.hero, self.wipe_armed = Hero(), False
                self.go("create")
            else:
                self.wipe_armed = True
                self.say("This replaces your saved hero. Click again to confirm.", 3.0)

    def create(self, keys):
        ui, h = self.ui, self.hero
        ui.s.fill((26, 20, 40))
        ui.text("WHO SEEKS THE CROWN?", (320, 24), (255, 220, 120), 30, "center")
        ui.panel((10, 44, 184, 266))
        bare = {s: None for s in SLOTS}
        show = dict(h.gear) if self.editing else bare
        if self.show_armor and not self.editing:       # preview how the favourite colour looks on gear
            show = {**bare, **{s: {"slot": s, "kind": k, "ilvl": 4, "rarity": 1}
                    for s, k in (("weapon", "Sword"), ("shield", "Kite Shield"), ("chest", "Mail"),
                                 ("gloves", "Gloves"), ("orb", "Orb"))}}
        img = hero_sprite(h.look, show, 6)
        ui.s.blit(img, img.get_rect(center=(102, 144)))
        ui.text("as equipped" if self.editing else "with gear" if self.show_armor else "starting out", (102, 241), (160, 150, 185), anchor="center")
        switch = pygame.Rect(18, 258, 168, 42)
        hot = ui.over(switch) and not self.editing
        if not self.editing:
            ui.panel(switch, (62, 48, 88) if hot else (44, 34, 66))
            ui.text("Show armor", (28, 273), (255, 220, 120))
            track = pygame.Rect(132, 269, 44, 20)
            pygame.draw.rect(ui.s, (80, 170, 100) if self.show_armor else (90, 82, 110), track, border_radius=10)
            pygame.draw.circle(ui.s, (245, 240, 230), (track.right - 10 if self.show_armor else track.x + 10, track.centery), 8)
        if hot and ui.click:
            self.show_armor = not self.show_armor
        for i, (name, opts) in enumerate(LOOK_OPTIONS.items()):
            avail = [j for j, o in enumerate(opts) if look_ok(h, name, j, o, self.beaten)]
            if h.look[name] not in avail:
                h.look[name] = avail[0]
            x, y = (202 if i < 6 else 420), 44 + (i % 6) * 45
            ui.panel((x, y, 210, 41))
            ui.text("Favorite Color" if name == "Favorite" else name, (x + 105, y + 11), (255, 220, 120), 15, "center")
            label, col = opts[h.look[name]]
            if name == "Skin" and col is None:
                col = PAL["f"]
            if name == "Eyes" and col is None:
                col = PAL["k"]
            if col:
                pygame.draw.rect(ui.s, col, (x + 38, y + 22, 22, 12))
            ui.text(label, (x + 118 if col else x + 105, y + 28), size=17, anchor="center")
            for bx, step, arrow in ((x + 6, -1, "<"), (x + 180, 1, ">")):
                if ui.button((bx, y + 18, 24, 19), arrow):
                    h.look[name] = avail[(avail.index(h.look[name]) + step) % len(avail)]
        if ui.button((150, 320, 130, 26), "Randomize [R]") or pygame.K_r in keys:
            h.look = {k: random.choice([j for j, o in enumerate(v) if look_ok(h, k, j, o, self.beaten)]) for k, v in LOOK_OPTIONS.items()}
        back = ui.button((10, 320, 100, 26), "< Back")
        if back and self.editing:
            h.look = self.edit_look                         # cancel: keep the old look
            self.editing = False
            self.go("play")
            return
        if back:
            self.draft = dict(h.look)                       # keep the design for the title screen and next time
            if not self.saved and not self.admin:
                Storage.write({"draft": self.draft, **self.flags()})
            self.go("title")
            return
        if self.editing:
            if ui.button((360, 320, 130, 26), "Done [Enter]") or pygame.K_RETURN in keys:
                self.editing = False
                self.go("play")
                self.save()
            return
        if ui.button((360, 320, 130, 26), "Begin [Enter]") or pygame.K_RETURN in keys:
            self.draft = None
            self.battle, self.tab, self.cam, self.cam_to = None, "map", 0.0, 0.0
            self.go("play")
            self.play_scene("intro")
            self.save()

    def top_bar(self):
        ui, h = self.ui, self.hero
        pygame.draw.rect(ui.s, (18, 14, 30), (0, 0, W, 20))
        ready = {"attr": h.points > 0, "forge": h.forge_ready(),
                 "skill": any(h.skill_ready(k) and h.skill_points >= SKILLS[k][3] for k in SKILLS)}
        for i, (tab, name) in enumerate(TABS):
            label = f"{'Battle' if tab == 'map' and self.battle else name} [{self.key_name(tab)}]"
            r = pygame.Rect(2 + i * 66, 1, 63, 17)
            if ui.button(r, label, active=self.tab == tab, size=14):
                self.open_tab(tab)
            if ready.get(tab):
                pulse = 190 + int(math.sin(self.t * 6) * 60)
                pygame.draw.rect(ui.s, (255, pulse, 80), r.inflate(2, 2), 2, border_radius=4)
        ui.text(f"Lv {h.level}", (338, 5), (140, 200, 255))
        ui.bar((376, 7, 112, 6), h.xp / h.xp_need(), (90, 160, 255))
        if ui.over((336, 0, 155, 20)):
            ui.tip = [f"XP {h.xp}/{h.xp_need()}", f"Each level gives {POINTS_PER_LEVEL} attribute points."]
        if "ending" in h.seen:                       # the Monarch is beaten: the Triune Crown is yours, no text
            ui.s.blit(crown_image(1), (603, 4))
            if ui.over((580, 0, 60, 20)):
                ui.tip = ["The Triune Crown", "Whole again, and yours."]
        elif "ascension" in h.seen:                  # the Monarch has taken the shards
            ui.text("Crown taken", (630, 5), (170, 130, 200), anchor="topright")
        else:
            pending = self.celebrate if self.celebrate in h.shards else None      # still flying to its slot
            ui.text(f"Crown {len(h.shards) - (pending is not None)}/3", (570, 5), (255, 220, 120), anchor="topright")
            for i in range(3):
                draw_shard(ui.s, 586 + i * 18, 10, i, i in h.shards and i != pending, 8)

    def map_secrets(self, mouse, cam):
        """Clicks on the world itself: dummies, the trainer's hut, the chapel bell, birds, rabbits and wolves."""
        ui, h, t, c = self.ui, self.hero, self.t, self.hero.counts
        wx, wy = mouse[0] + cam, mouse[1]

        def near(x, y, r):
            return (wx - x) ** 2 + (wy - y) ** 2 <= r * r
        for dx in (-25, 25):                                                       # Training Yard dummies
            if near(45 + dx, 134, 12):
                c["dummy_hits"] = c.get("dummy_hits", 0) + 1
                MAP_FX.append(["straw", 45 + dx, 130, t])
                MAP_FX.append(["text", 45 + dx, 114, t, "Thwack!", (255, 230, 150)])
                ui.click = False
                return
        if pygame.Rect(48, 64, 30, 32).collidepoint(wx, wy):                       # the trainer's hut
            left = [k for k, done in (("rabbitfoot", "rabbitfoot" in h.seen), ("feather", "feather" in h.seen),
                                      ("furcoat", "furcoat" in h.seen), ("dummy", "dummy" in h.achv), ("bell", "bell" in h.achv)) if not done]
            text = TRAINER_HINTS[random.choice(left)] if left and random.random() < .15 else random.choice(TRAINER_TIPS)
            MAP_FX[:] = [f for f in MAP_FX if f[0] != "speech"] + [["speech", 62, 62, t, text]]
            ui.click = False
            return
        if h.visible_regions() > 1 and pygame.Rect(590, 29, 38, 70).collidepoint(wx, wy):     # the Ash Chapel
            c["bell_rings"] = c.get("bell_rings", 0) + 1
            MAP_FX[:] = [f for f in MAP_FX if f[0] != "bell"] + [["bell", 615, 50, t]]
            ui.click = False
            return
        for i in range(5):                                                         # birds over the March
            bx, by = bird_pos(i, t)
            if near(bx, by, 10):
                if "feather" not in h.seen:
                    h.seen.add("feather")
                    self.toasts.append(("Feather Hat", "New look unlocked!"))
                    MAP_FX.append(["feather", bx, by, t])
                    self.save()
                else:
                    MAP_FX.append(["text", bx, by - 6, t, "Tweet!", (200, 235, 255)])
                ui.click = False
                return
        for i, (reg, _, _, _, _, kind) in enumerate(CRITTERS):
            if reg >= h.visible_regions() or i in CRITTER_OFF:
                continue
            px, py, face = critter_pos(i, t)
            if not near(px, py - 4, 10):
                continue
            if kind == "rabbit":
                if "rabbitfoot" not in h.seen:
                    h.seen.add("rabbitfoot")
                    h.give(rabbit_foot())
                    self.toasts.append(("Rabbit's Foot", "Added to your loot!"))
                    self.save()
                MAP_FX.append(["text", px, py - 16, t, "!", (255, 240, 170)])
                CRITTER_OFF[i] = {"mode": "hide", "t0": t, "gone": 14, "x": px, "y": py, "face": -face}
            else:
                c["wolf_howls"] = c.get("wolf_howls", 0) + 1
                CRITTER_OFF[i] = {"mode": "howl", "t0": t, "gone": 45, "x": px, "y": py, "face": face}
                MAP_FX.append(["text", px, py - 22, t, "AWOOOO!", (225, 240, 255)])
                if c["wolf_howls"] >= 3 and "furcoat" not in h.seen:
                    h.seen.add("furcoat")
                    self.toasts.append(("White Mink Coat", "New look unlocked!"))
                    self.save()
            ui.click = False
            return

    def draw_map_fx(self, s, cam):
        ui, t = self.ui, self.t
        life = {"straw": .8, "text": 1.1, "feather": 1.8, "bell": 2.6, "speech": 5.0}
        MAP_FX[:] = [f for f in MAP_FX if t - f[3] < life[f[0]]]
        for f in MAP_FX:
            kind, x, y, t0 = f[:4]
            age, sx = t - t0, int(x - cam)
            if not -60 < sx < W + 60:
                continue
            if kind == "straw":
                for j in range(9):
                    s.fill((225, 190, 95) if j % 2 else (190, 150, 70), (int(sx + (j - 4) * 5 * age), int(y - 16 * age + 46 * age * age * (.6 + j % 3 * .3)), 2, 2))
            elif kind == "text":
                ui.text(f[4], (sx, int(y - age * 16)), f[5], 15, "center")
            elif kind == "feather":
                fx, fy = sx + math.sin(age * 6) * 6, y + age * 24
                pygame.draw.polygon(s, (190, 225, 245), [(fx, fy), (fx + 3, fy + 5), (fx, fy + 9), (fx - 3, fy + 5)])
                pygame.draw.line(s, (120, 190, 230), (fx, fy), (fx, fy + 10))
            elif kind == "bell":
                ang = math.sin(age * 13) * .75 * max(0.0, 1 - age / 2.4)
                px_, py_ = sx, y - 6
                s.fill((28, 20, 30), (sx - 5, int(y) - 8, 9, 11))               # clear the idle bell, then swing the real one
                pts = [(px_ + math.cos(ang) * dx - math.sin(ang) * dy, py_ + math.sin(ang) * dx + math.cos(ang) * dy)
                       for dx, dy in ((-3, 0), (3, 0), (5, 9), (-5, 9))]
                pygame.draw.polygon(s, (230, 185, 70), pts)
                pygame.draw.polygon(s, (120, 80, 30), pts, 1)
                cx_, cy_ = px_ - math.sin(ang) * 11, py_ + math.cos(ang) * 11
                pygame.draw.circle(s, (90, 60, 30), (int(cx_), int(cy_)), 2)
                for k in range(3):
                    rr = (age * 46 + k * 11) % 33
                    if age < 2.0:
                        pygame.draw.circle(s, (255, 230, 150), (sx, y + 3), int(rr) + 4, 1)
                if age < .9:
                    ui.text("DONG", (sx, y - 22 - int(age * 10)), (255, 235, 170), 18, "center")
            elif kind == "speech":
                lines = ui.wrap(f[4], 150, 14)
                bw, bh = 160, len(lines) * 12 + 8
                r = pygame.Rect(max(4, min(W - bw - 4, sx - 10)), max(2, int(y) - bh - 6), bw, bh)
                ui.panel(r, (30, 24, 46))
                for j, line in enumerate(lines):
                    ui.text(line, (r.x + 6, r.y + 5 + j * 12), (235, 228, 205), 14)

    def node_label(self, msg, x, y, color):
        w = self.ui.font(15).size(msg)[0] + 10
        pygame.draw.rect(self.ui.s, (24, 18, 32), (x - w // 2, y - 7, w, 14), border_radius=6)
        self.ui.text(msg, (x, y), color, 15, "center")

    def map_zoomed(self, keys, mouse):
        """The scroll wheel zooms the map: it is drawn on a wider (or narrower) canvas and scaled to fit."""
        global W
        ui = self.ui
        if self.node is not None or self.reveal is not None:
            self.mzoom = 1.0
        elif ui.wheel:
            z0 = self.mzoom
            self.mzoom = max(0.6, min(1.8, z0 * 1.12 ** ui.wheel))
            shift = (W / z0 - W / self.mzoom) / 2             # zoom around the middle of the view
            self.cam += shift
            self.cam_to += shift
        z = self.mzoom
        if abs(z - 1) < 0.03:
            self.mzoom = 1.0
            return self.map_view(keys, mouse)
        vw, vh = int(W / z), int(VIEW.h / z)
        th = max(VIEW.h, vh)
        if _cache.get("mz_key") != (vw, th):
            _cache["mz_key"], _cache["mz"] = (vw, th), pygame.Surface((vw, th))
        tmp, hud = _cache["mz"], _cache.setdefault("mz_hud", pygame.Surface((W, VIEW.h), pygame.SRCALPHA))
        tmp.fill((14, 10, 24))
        hud.fill((0, 0, 0, 0))
        oy = max(0, (vh - VIEW.h) // 2)
        top = 0 if z < 1 else max(0, min(VIEW.h - vh, 118 - vh // 2))
        real, rmouse = ui.s, ui.mouse
        wm = (mouse[0] / z, mouse[1] / z + top - oy) if mouse[0] > -50 else mouse
        self.zhud, self.zmouse = hud, mouse
        W = vw
        ui.s, ui.mouse = tmp.subsurface((0, oy, vw, VIEW.h)), wm
        try:
            self.map_view(keys, wm)
        finally:
            W = 640
            ui.s, ui.mouse, self.zhud = real, rmouse, None
        real.blit(pygame.transform.scale(tmp.subsurface((0, top, vw, vh)), (W, VIEW.h)), (0, 0))
        real.blit(hud, (0, 0))

    def map_view(self, keys, mouse):
        ui, h = self.ui, self.hero
        s = ui.s
        inside = s.get_rect().collidepoint(mouse)
        reachable = [n for n in range(len(NODES)) if h.unlocked(n) and NODES[n][1] < h.visible_regions()]
        newest = next((n for n in reachable if n not in h.cleared and n != HOLE_NODE), reachable[-1] if reachable[-1] != HOLE_NODE else reachable[-2])
        if self.frontier != newest or self.cursor not in reachable:           # jump to the newest level
            self.frontier = self.cursor = newest
            self.cam_to = NODES[self.cursor][2][0] - W // 2
        step = (bool(keys & {pygame.K_RIGHT, pygame.K_UP}) - bool(keys & {pygame.K_LEFT, pygame.K_DOWN}))
        held = pygame.key.get_pressed()
        hd = bool(held[pygame.K_RIGHT] or held[pygame.K_UP]) - bool(held[pygame.K_LEFT] or held[pygame.K_DOWN])
        if step:
            self.rep_t = -.3                                                  # a tap moves one level; holding repeats after a short delay
        elif hd:
            self.rep_t = getattr(self, "rep_t", -.3) + self.dt
            if self.rep_t >= .11:
                self.rep_t -= .11
                step = hd
        else:
            self.rep_t = -.3
        jump = None
        if step:
            jump = reachable[max(0, min(len(reachable) - 1, reachable.index(self.cursor) + step))]
        for i, k in enumerate(NUMBER_KEYS[:3]):
            if k in keys and i < h.visible_regions():
                self.cam_to = (0, 440, 880)[i]
                jump = next((n for n in reachable if NODES[n][1] == i), self.cursor)
        if jump is not None:
            self.cursor = jump
            if self.node is not None:
                self.node = jump
            if step or self.node is not None:
                self.cam_to = NODES[jump][2][0] - W // 2
        if self.node is None and ui.down and self.drag is not None:
            self.cam_to -= mouse[0] - self.drag
            self.cam = self.cam_to
            self.drag = mouse[0]
        else:
            self.drag = mouse[0] if ui.down and inside else None
        if self.reveal is not None and self.reveal_t == 0:
            self.cam_to, self.reveal_t = REGION_X[self.reveal] - (60 if self.reveal < 3 else 0), 2.0
        edge = MAP_W if h.visible_regions() == 4 else REGION_X[3]
        self.cam_to = max(0, min(edge - W, self.cam_to))
        self.cam = max(0, min(edge - W, self.cam))             # dragging can never peek past the edge
        self.cam += (self.cam_to - self.cam) * 0.2
        cam = int(self.cam)
        visible = h.visible_regions()
        s.blit(world_map(visible), (-cam, 0))
        for n, node in enumerate(NODES):                       # dirt roads
            if n == 0 or node[1] >= visible:
                continue
            pts = [(p.x - cam, p.y) for p, wet in zip(road_points(n), lava_mask(n)) if not wet and (node[1] < 3 or p.x <= BORDERS[2][0])]
            if not pts:
                continue
            open_ = h.unlocked(n)
            for radius, color in ((5, (70, 48, 34)), (3, (214, 178, 116) if open_ else (112, 100, 96))):
                for p in pts:
                    pygame.draw.circle(s, color, p, radius)
            if open_:
                p = pts[int(self.t * 24 + n) % len(pts)]
                pygame.draw.circle(s, (255, 245, 190), p, 2)
        edge = REGION_X[min(visible, 3)] if visible < 4 else MAP_W
        s.blit(map_overlay(), (0, 0), (cam, 0, max(0, min(W, edge - cam)), VIEW.h))
        map_life(s, cam, self.t, visible)
        draw_borders(s, cam, visible)
        busy = self.node is not None
        for n, (name, reg, (x, y), *_) in enumerate(NODES):
            x -= cam
            if not -40 < x < W + 40 or reg >= visible:
                continue
            open_, done = h.unlocked(n), n in h.cleared
            if n == HOLE_NODE:                                # the post-game hub: animated, no marker
                if not open_:
                    continue
                draw_hub_hole(s, x, y, self.t)
                if not busy:
                    self.node_label(name, x, y + 30, (255, 220, 170))
                    if (mouse[0] - x) ** 2 + (mouse[1] - y) ** 2 < 34 ** 2:
                        ui.tip = [name, "Extra game modes", "Click to enter"]
                        if ui.click:
                            ui.click = False
                            self.node = self.cursor = n
                continue
            shard = SHARD_NODES.get(n)
            boss = shard is not None or n == FINAL_NODE
            rad = 16 if boss else 9
            if boss:      # shard and throne battles: spinning rays, double ring
                glow = SHARD_COLORS[shard] if shard is not None else (230, 190, 255)
                for j in range(10):
                    a = self.t * 0.8 + j * math.pi / 5
                    far = 31 + (j % 2) * 7 + math.sin(self.t * 4 + j) * 2
                    pygame.draw.polygon(s, (255, 240, 170) if j % 2 else glow,
                                        [(x + math.cos(a - 0.12) * 20, y + math.sin(a - 0.12) * 20),
                                         (x + math.cos(a) * far, y + math.sin(a) * far),
                                         (x + math.cos(a + 0.12) * 20, y + math.sin(a + 0.12) * 20)])
                pygame.draw.circle(s, (20, 16, 28), (x, y), 23)
                pygame.draw.circle(s, glow, (x, y), 21, 3)
            if open_ and not done:
                g = int(rad + (10 if boss else 4) + math.sin(self.t * 5) * 2)
                pygame.draw.circle(s, (255, 240, 130), (x, y), g, 2)
            pygame.draw.ellipse(s, (30, 24, 36), (x - rad - 2, y + rad - 4, rad * 2 + 5, 9))
            pygame.draw.circle(s, (20, 16, 28), (x, y), rad + 2)
            col = (80, 180, 90) if done else ((200, 60, 60) if boss else (240, 180, 60)) if open_ else (95, 90, 105)
            pygame.draw.circle(s, shade(col, -40), (x, y), rad)
            pygame.draw.circle(s, col, (x, y - 2), rad - 2)
            pygame.draw.circle(s, (255, 240, 200), (x, y), rad, 1)
            if boss:
                gold = (255, 220, 80) if open_ else (150, 140, 120)
                pygame.draw.polygon(s, gold, [(x - 9, y + 6), (x - 10, y - 7), (x - 4, y - 1), (x, y - 10), (x + 4, y - 1), (x + 10, y - 7), (x + 9, y + 6)])
            elif done:      # waving flag
                wave = math.sin(self.t * 6 + n) * 2
                pygame.draw.line(s, (60, 40, 30), (x, y), (x, y - 20), 2)
                pygame.draw.polygon(s, h.fav, [(x + 1, y - 20), (x + 13, y - 17 + wave), (x + 1, y - 12)])
            elif not open_:
                pygame.draw.rect(s, (40, 36, 48), (x - 4, y - 1, 9, 7))
                pygame.draw.arc(s, (40, 36, 48), (x - 3, y - 6, 7, 10), 0, math.pi, 2)
            if shard is not None:
                draw_shard(s, x, y - 44 + math.sin(self.t * 3) * 3, shard, True, 11)
            if not busy:
                self.node_label(name, x, y + rad + (15 if boss else 10), (255, 255, 255) if open_ else (180, 175, 195))
                if shard is not None:
                    tag = "SHARD CLAIMED" if shard in h.shards else "CROWN SHARD"
                    ui.panel((x - 45, y + 38, 90, 14), (50, 30, 50), SHARD_COLORS[shard])
                    ui.text(tag, (x, y + 45), (255, 230, 140), 14, "center")
                if (mouse[0] - x) ** 2 + (mouse[1] - y) ** 2 < (rad + 4) ** 2:
                    ui.tip = [name, f"Recommended power {self.node_power(n)}", "Click to select" if open_ else "Locked"]
                    if ui.click and open_:
                        ui.click = False
                        self.node = self.cursor = n
        self.draw_map_fx(s, cam)
        if not busy and ui.click and inside:
            self.map_secrets(mouse, cam)
        if busy:
            self.node_panel(keys)
            return
        n = self.cursor
        name, reg, (x, y), *_ = NODES[n]
        x -= cam
        if -20 < x < W + 20:                       # bouncing pointer over the keyboard selection
            top = y - (66 if n in SHARD_NODES else 40 if n == FINAL_NODE else 44 if n == HOLE_NODE else 30) + int(math.sin(self.t * 6) * 3)
            for grow, c in ((2, (30, 20, 40)), (0, (255, 240, 130))):
                pygame.draw.polygon(s, c, [(x - 7 - grow, top - grow), (x + 7 + grow, top - grow), (x, top + 9 + grow)])
        hud = self.zhud
        wmouse = ui.mouse
        if hud:
            ui.s, ui.mouse = hud, self.zmouse          # zoomed: captions and arrows stay full size
        if self.reveal is None and self.celebrate is None:
            mine, rec = h.power(), self.node_power(n)
            ui.panel((140, 178, 360, 19), (30, 24, 46))
            ui.text(f"{name}  -  power {rec} (yours {mine})  -  [Space] play" if n != HOLE_NODE else f"{name}  -  extra game modes  -  [Space] enter", (320, 188),
                    (150, 235, 150) if mine >= rec else (250, 190, 150), 15, "center", 350)
            if pygame.K_SPACE in keys:
                if abs(NODES[n][2][0] - self.cam - W / 2) < W / 2:
                    self.start_battle(n)
                    return
                self.cam_to = NODES[n][2][0] - W // 2     # scrolled away: show it first
        here = sum(cam + W // 2 >= b for b in REGION_X[1:4])          # the borders carry signs; this names where you are
        if here < visible:
            ui.text(REGIONS[here][0].upper(), (8, 6), (255, 230, 160), 20)
        if hud:
            ui.s, ui.mouse = s, wmouse
        for reg in range(visible, 3):
            cx = REGION_X[reg] + (150 if reg == 1 else 210) - cam
            if 100 < cx < W - 100:
                ui.text("UNEXPLORED", (cx, 124), (215, 215, 225), 22, "center")
                ui.text("Claim the previous crown shard", (cx, 140), (185, 185, 200), 15, "center")
        if self.reveal is not None and self.reveal_t > 0:     # fog lifting off a new region
            self.reveal_t -= self.dt
            fog = _cache.get("fog") or _cache.setdefault("fog", pygame.Surface((W, VIEW.h)))
            fog.fill((120, 120, 135))
            fog.set_alpha(int(220 * max(0, self.reveal_t - 0.6) / 1.4))
            s.blit(fog, (0, 0))
            ui.panel((130, 40, 380, 34))
            ui.text(f"{REGIONS[self.reveal][0].upper()} REVEALED", (320, 57), (255, 235, 140), 30, "center")
            if self.reveal_t <= 0:
                self.reveal, self.reveal_t = None, 0.0
        if hud:
            ui.s, ui.mouse = hud, self.zmouse
        for x, d, arrow in ((4, -220, "<"), (616, 220, ">")):
            if ui.button((x, 178, 20, 18), arrow):
                self.cam_to += d
        if hud:
            ui.s, ui.mouse = s, wmouse

    def node_panel(self, keys):
        if self.node == HOLE_NODE:
            return self.hub_panel(keys)
        ui, h, n = self.ui, self.hero, self.node
        s = ui.s
        veil = _cache.get("dim") or _cache.setdefault("dim", pygame.Surface((W, VIEW.h)))
        veil.set_alpha(110)
        s.blit(veil, (0, 0))
        name, reg, _, _, ilvl, _, waves = NODES[n]
        r = pygame.Rect(120, 10, 400, 180)
        ui.panel(r)
        x = r.x + 12
        ui.text(name, (x, r.y + 10), (255, 220, 120), 21)
        mine, rec = h.power(), self.node_power(n)
        ui.text(f"Power {rec}   (yours {mine})", (x, r.y + 29), (110, 230, 110) if mine >= rec else (240, 110, 100))
        foes = sorted({ENEMIES[k.split(":")[0]]["name"] for wave in waves for k in wave if k[0] != "+"})
        threats = sorted({m for wave in waves for k in wave for m in
                          ([k[1:]] if k[0] == "+" else k.split(":")[1:])}
                         | {INNATE[k.split(":")[0]] for wave in waves for k in wave if k.split(":")[0] in INNATE})
        if len(foes) > 4:
            foes = foes[:3] + [f"and {len(foes) - 3} more"]
        for i, f in enumerate(foes):
            ui.text("- " + f, (x, r.y + 45 + i * 12))
        ui.text(f"{len(waves)} waves, level {ilvl} loot", (x, r.y + 97), (180, 170, 200))
        best = len(drop_weights(ilvl)) - 1
        ui.text(f"Best drop: {RARITIES[best][0]}", (x, r.y + 112), RARITIES[best][1])
        for j, mod in enumerate(threats):
            ix, iy = r.x + 210 - j * 18, r.y + 102
            mod_icon(s, ix, iy, mod)
            if ui.over((ix - 8, iy - 8, 16, 16)):
                who = sorted({ENEMIES[k]["name"] for k in (x.split(":")[0] for wave in waves for x in wave)
                              if k in CARRIERS[mod]})
                ui.tip = [MODS[mod][0], MODS[mod][2]] + (["Carried by:"] + who if who else [])
        pygame.draw.line(s, (80, 70, 110), (r.x + 226, r.y + 12), (r.x + 226, r.bottom - 12))
        for i, line in enumerate(ui.wrap(place_text(n, self.hero), 152, 17)):
            ui.text(line, (r.x + 236, r.y + 14 + i * 14), (210, 200, 235), 17)
        if n in SHARD_NODES:
            ui.text("Guards a crown shard", (x, r.y + 130), SHARD_COLORS[SHARD_NODES[n]])
        self.auto_button((r.x + 236, r.bottom - 28, 152, 20))
        if ui.button((x, r.bottom - 28, 138, 20), "Start [Space]") or pygame.K_SPACE in keys:
            self.start_battle(n)
        elif ui.button((x + 146, r.bottom - 28, 60, 20), "Close") or pygame.K_ESCAPE in keys:
            self.node = None

    def node_power(self, n):
        return round(30 * NODES[n][3] * (1.15 if n == FINAL_NODE or n in SHARD_NODES else 1))

    def battle_view(self, keys, mouse):
        ui, b = self.ui, self.battle
        shake = b.shake > 0
        tip = b.draw(ui, mouse)
        if shake:
            ui.s.scroll(random.randint(-3, 3), random.randint(-3, 3))
        if tip:
            ui.tip, ui.fixed_tip = tip, True
        self.auto_button((548, 26, 86, 18))
        if b.mode == "trial":
            ui.text(f"{int(b.fight_t // 60)}:{b.fight_t % 60:04.1f}", (94, 76), (255, 230, 150), 20, "center")
        if not b.over:
            self.auto_t = 0.0
            on_button = False
            for i, (name, short, desc) in enumerate(ABILITIES):
                r = pygame.Rect(404 + i * 77, 176, 73, 20)
                owned, used = i in self.hero.shards, i in b.used
                label = f"{i + 1} {short}" if owned and not used else f"{i + 1} used" if used else f"{i + 1} locked"
                pressed = ui.button(r, label, owned and not used, size=15)
                if owned and not used:
                    pygame.draw.rect(ui.s, SHARD_COLORS[i], r, 2, border_radius=3)
                if ui.over(r):
                    on_button = True
                    ui.tip = [name if owned else "Locked crown shard attack", desc if owned else "Claim this shard to unlock it.",
                              "Upgrade it in the skill tree. Once per battle."]
                if pressed or NUMBER_KEYS[i] in keys:
                    b.ability(i)
            if ui.button((548, 6, 86, 18), "Retreat [Esc]", size=14) or pygame.K_ESCAPE in keys:
                self.battle = None
                self.set_auto(False)
                self.save()
            elif ui.click and ui.s.get_rect().collidepoint(mouse) and not on_button:
                b.click(mouse)
            return
        if b.mode:
            return self.special_results(b, keys)
        ui.panel((170, 30, 300, 136))
        won = b.over == "VICTORY"
        ui.text(b.over, (320, 50), (255, 220, 90) if won else (240, 100, 100), 34, "center")
        ui.text(f"XP +{b.xp}    Drops: {len(b.loot)} (in your loot)", (320, 75), anchor="center")
        msg = (f"LEVEL UP!  +{b.ups * POINTS_PER_LEVEL} attribute points" if b.ups
               else "" if won else "Train, upgrade gear, and try again.")
        if msg:
            ui.text(msg, (320, 93), (140, 220, 255), anchor="center")
        if b.first_clear:
            ui.text("First clear!  +1 SKILL POINT", (320, 110), (210, 160, 255), anchor="center")
        elif won and b.node == 0 and 1 not in self.hero.cleared:
            ui.text("Mossy Gate awaits when you're stronger.", (320, 110), (200, 190, 215), anchor="center")
        after = b.node + 1
        onward = won and after < len(NODES) and after != HOLE_NODE and self.hero.unlocked(after)
        spots = (176, 274, 372) if onward else (190, None, 325)
        wide = 92 if onward else 125
        if self.auto and self.celebrate is None and (self.auto == 1 or onward):
            self.auto_t += self.dt
            ui.text(f"Auto {'next' if self.auto == 2 else 'replay'} in {max(0, math.ceil(1.8 - self.auto_t))}...", (320, 160), (150, 210, 255), 15, "center")
            if self.auto_t >= 1.8:
                self.auto_t = 0.0
                if self.auto == 2:
                    self.cursor = after
                self.start_battle(after if self.auto == 2 else b.node)
                return
        if self.celebrate is not None:               # a graphic or cutscene is coming: no input until it is done
            return
        if ui.button((spots[0], 132, wide, 22), "Replay [Space]" if onward else "Fight again [Space]") \
                or pygame.K_SPACE in keys:
            self.start_battle(b.node)
        elif onward and (ui.button((spots[1], 132, wide, 22), "Next [Tab]") or pygame.K_TAB in keys):
            self.cursor = after
            self.start_battle(after)
        elif ui.button((spots[2], 132, wide, 22), "Map [Esc]") or pygame.K_ESCAPE in keys:
            self.battle = None
            self.set_auto(False)

    def attr_view(self, keys):
        ui, h = self.ui, self.hero
        ui.s.fill((26, 20, 40))
        st = h.stats()
        ui.panel((8, 4, 330, 192))
        ui.text(f"ATTRIBUTES     Points: {h.points}", (20, 11), (255, 220, 120), 19)
        for i, (key, (name, _, gain, help_)) in enumerate(ATTRS.items()):
            y = 28 + i * 23
            ui.text(f"[{i + 1}]  {name}", (20, y + 5), size=17)
            val = f"{st[key]:.2f}/s" if key == "aspd" else f"{st[key]}"
            ui.text(val, (270, y + 5), size=17, anchor="topright")
            if ui.over((16, y, 262, 20)):
                extra = {"armor": f"Reduces damage taken by {st['reduce']:.0%}.",
                         "agility": f"Dodge chance {st['dodge']:.0%}.",
                         "divinity": f"Crit {st['crit']}%, loot luck +{st['luck']:.0%}.",
                         "aspd": f"One attack every {1 / st['aspd']:.2f}s."}.get(key)
                ui.tip = [f"{name} {val}", help_] + ([extra] if extra else [])
            r = pygame.Rect(292, y + 1, 30, 20)
            if ui.over(r):
                n = h.stats(extra=key)
                ui.tip = [f"Next point: +{gain}{'%' if key == 'aspd' else ''} {name}",
                          f"Eff. DPS {st['dps']:.1f} -> {n['dps']:.1f}",
                          f"Eff. Health {st['ehp']:.0f} -> {n['ehp']:.0f}"]
                if key == "agility":
                    ui.tip.append(f"Dodge {st['dodge']:.1%} -> {n['dodge']:.1%}")
                if key == "divinity":
                    ui.tip.append(f"Loot luck {st['luck']:.1%} -> {n['luck']:.1%}")
            if (ui.button(r, "+", h.points > 0) or NUMBER_KEYS[i] in keys) and h.points > 0:
                h.points -= 1
                h.spent[key] += 1
                self.gear_changed()
        ui.panel((348, 4, 284, 192))
        ui.text("SUMMARY", (360, 11), (255, 220, 120), 19)
        rows = [("Crit chance", f"{st['crit']}%", f"{st['crit']}% of hits deal x{st['critx']} damage."),
                ("Effective DPS", f"{st['dps']:.1f}", "Average damage per second."),
                ("Effective Health", f"{st['ehp']:.0f}", "Damage needed to kill you, after armor and dodge."),
                ("Damage reduction", f"{st['reduce']:.0%}", f"armor / (armor + {ARMOR_K})"),
                ("Dodge chance", f"{st['dodge']:.0%}", "From Agility and Shadow skills."),
                ("Loot luck", f"+{st['luck']:.0%}", "More drops and better rarity, from Divinity."),
                ("Shield", f"{st['shield']}", "Soaks poison, burn and SMASH hits. Learn Energy Shield."),
                ("Power", f"{h.power(st)}", "Overall strength; compare with map locations.")]
        for i, (label, val, tip) in enumerate(rows):
            y = 31 + i * 20
            ui.text(label, (362, y), size=17)
            ui.text(val, (618, y), size=17, anchor="topright")
            if ui.over((358, y - 3, 266, 18)):
                ui.tip = [tip]

    def forge_view(self, keys):
        ui, h = self.ui, self.hero
        ui.s.fill((30, 20, 30))
        for i in range(40):
            ui.s.set_at(((i * 83) % W, int(200 - (self.t * (14 + i % 13) + i * 31) % 200)), (255, 150, 60))
        ready = h.forge_ready()
        ui.panel((60, 6, 520, 188))
        ui.text("THE SCRAP FORGE", (320, 22), (255, 200, 110), 26, "center")
        ui.text(f"Scrap loot (hover it and press {self.key_name('scrap')}) to fill the bar.", (320, 42), (190, 175, 195), anchor="center")
        ui.text("REWARD READY!" if ready else "NEXT REWARD", (320, 62), (255, 225, 110) if ready else (180, 170, 200), anchor="center")
        ui.text(h.reward[2], (320, 80), (255, 235, 140), 27, "center")
        goal = h.forge_goal()
        ui.bar((100, 98, 440, 18), h.scrap_bar / goal, (255, 200, 60) if ready else (235, 140, 50))
        for i in range(5):      # embers
            x = 100 + int((self.t * 40 + i * 97) % max(1, 440 * min(1, h.scrap_bar / goal) + 1))
            pygame.draw.rect(ui.s, (255, 230, 140), (x, 102 + (i * 5) % 12, 2, 2))
        extra = h.scrap_bar - goal
        ui.text(f"{goal} / {goal} scrap  (+{extra} carries over)" if ready else f"{h.scrap_bar} / {goal} scrap",
                (320, 129), anchor="center")
        r = pygame.Rect(240, 142, 160, 28)
        if ready:
            g = int(4 + math.sin(self.t * 6) * 3)
            pygame.draw.rect(ui.s, (255, 215, 90), r.inflate(g * 2, g), 2, border_radius=6)
        pressed = ui.button(r, "CLAIM REWARD [Space]" if ready else "Keep scrapping", ready, size=19)
        held = pygame.key.get_pressed()[pygame.K_SPACE] and self.celebrate is None
        self.claim_hold = self.claim_hold + self.dt if held else 0.0
        again = self.claim_hold > 0.3           # hold Space to collect every waiting reward
        if again:
            self.claim_hold -= 0.12
        if pressed or (ready and (pygame.K_SPACE in keys or again) and self.celebrate is None):
            label = h.claim()
            self.say(f"Claimed: {label}", 2.5)
            self.save()
        ui.text(f"Claimed: {h.fills}   Item level {h.forge_level()}   Rarity boost +{h.forge_luck() * 30:.0f}%", (320, 182), (160, 200, 240), anchor="center")

    def settings_view(self):
        ui = self.ui
        ui.s.fill((22, 18, 36))
        ui.panel((130, 8, 380, 184))
        ui.text("OPTIONS", (320, 26), (255, 220, 120), 26, "center")
        ui.text("Brightness", (160, 44), size=19)
        ui.text(f"{round(self.brightness * 100)}%", (480, 44), size=19, anchor="topright")
        track = pygame.Rect(204, 68, 232, 10)
        ui.bar(track, (self.brightness - 0.6) / 0.8, (240, 200, 90))
        knob = track.x + int((self.brightness - 0.6) / 0.8 * track.w)
        ui.panel((knob - 5, 63, 11, 20), (200, 170, 100))
        for x, step, sign in ((166, -0.1, "-"), (450, 0.1, "+")):
            if ui.button((x, 63, 26, 20), sign):
                self.brightness = round(max(0.6, min(1.4, self.brightness + step)), 2)
                self.save()
        if ui.down and ui.over(track.inflate(0, 16)):
            self.brightness = round(0.6 + max(0, min(1, (ui.mouse[0] - track.x) / track.w)) * 0.8, 2)
        if ui.button((170, 92, 140, 26), "Save & Exit"):
            self.save()
            if self.save_note.startswith("SAVE FAILED"):       # stay put rather than lose progress silently
                self.say(self.save_note, 3.0)
            else:
                self.admin = False                             # leaving test mode keeps the real save
                self.battle = None
                self.set_auto(False)
                self.go("title")
                return
        if ui.button((330, 92, 140, 26), "Change Character"):
            self.editing, self.edit_look = True, dict(self.hero.look)
            self.go("create")
            return
        if ui.button((170, 124, 140, 26), "Controls"):
            self.controls = True
        if ui.button((330, 124, 140, 26), "Achievements"):
            self.achv_open = True
        if ui.button((170, 156, 140, 26), "Bestiary"):
            self.bestiary_open = True
        if ui.button((330, 156, 140, 26), "Collection"):
            self.collection_open = True
        ui.text(self.save_note, (320, 183), (140, 220, 160), 14, "center")

    def bestiary_view(self, keys):
        ui, h = self.ui, self.hero
        s = ui.s
        s.fill((22, 18, 36))
        kinds = list(ENEMIES)
        cols, cell = 8, 40
        rows = (len(kinds) + cols - 1) // cols
        vis = 3
        step = (pygame.K_RIGHT in keys) - (pygame.K_LEFT in keys) + cols * ((pygame.K_DOWN in keys) - (pygame.K_UP in keys))
        before = self.best_sel
        self.best_sel = max(0, min(len(kinds) - 1, self.best_sel + step))
        self.best_row = max(0, min(rows - vis, self.best_row - ui.wheel))
        sel_row = self.best_sel // cols
        if self.best_sel != before:                          # arrow keys drag the view along; the wheel scrolls freely
            if sel_row < self.best_row:
                self.best_row = sel_row
            elif sel_row >= self.best_row + vis:
                self.best_row = sel_row - vis + 1
        known = sum(h.counts.get("k_" + k, 0) >= lore_goal(k) for k in kinds)
        ui.panel((6, 4, 340, 192))
        ui.text("BESTIARY", (16, 9), (255, 220, 120), 20)
        ui.text(f"Lore found {known}/{len(kinds)}", (336, 12), (190, 180, 215), 15, "topright")
        for i in range(self.best_row * cols, min(len(kinds), (self.best_row + vis) * cols)):
            kind = kinds[i]
            r = pygame.Rect(12 + (i % cols) * (cell + 1), 34 + (i // cols - self.best_row) * (cell + 1), cell, cell)
            boss = "boss" in ENEMIES[kind]
            if i == self.best_sel:
                ui.panel(r, (62, 48, 88), (255, 220, 120))
            elif boss:
                ui.panel(r, (66, 36, 40), (255, 150, 60))
            else:
                ui.panel(r, (36, 28, 54))
            if boss:                                       # bosses get a double frame and corner studs
                pygame.draw.rect(s, (255, 200, 90), r.inflate(-6, -6), 1)
                for cx, cy in (r.topleft, r.topright, r.bottomleft, r.bottomright):
                    s.fill((255, 220, 120), (cx - 1 if cx == r.left else cx - 3, cy - 1 if cy == r.top else cy - 3, 4, 4))
            img = bestiary_image(kind, 30)
            met = h.counts.get("k_" + kind, 0) > 0
            if not met:
                img = silhouette(img)
            s.blit(img, img.get_rect(center=r.center))
            if h.counts.get("k_" + kind, 0) >= lore_goal(kind):
                pygame.draw.circle(s, (255, 220, 120), (r.right - 6, r.y + 6), 3)
            if ui.over(r):
                ui.tip = [ENEMIES[kind]["name"] if h.counts.get("k_" + kind, 0) else "???"]
                if ui.click:
                    self.best_sel = i
        scrollbar(s, 342, 34, 3 * (cell + 1) - 1, self.best_row, vis, rows)
        kind = kinds[self.best_sel]
        d = ENEMIES[kind]
        kills, goal = h.counts.get("k_" + kind, 0), lore_goal(kind)
        ui.panel((352, 4, 282, 192))
        img = bestiary_image(kind, 74, self.t)
        met = kills > 0
        s.blit(img if met else silhouette(img), img.get_rect(midbottom=(430, 92)))
        ui.text(d["name"] if met else "???", (480, 14), (255, 220, 120) if met else (130, 122, 150), 19, fit=150)
        ui.text(f"Defeated: {kills}", (480, 36), (190, 220, 255), 16)
        desc = f'"{LORE.get(kind, "Little is known of this creature.")}"' if met else "Defeat it once to learn what it is."
        for j, line in enumerate(ui.wrap(desc, 262, 16)):
            ui.text(line, (364, 104 + j * 13), (215, 205, 240) if met else (130, 122, 150), 16)
        pygame.draw.line(s, (80, 70, 110), (364, 138), (622, 138))
        if kills >= goal:
            ui.text("Lore", (364, 141), (255, 220, 120), 14)
            for j, line in enumerate(ui.wrap(DEEP_LORE.get(kind, d["name"]), 262, 14)[:4]):
                ui.text(line, (364, 153 + j * 11), (230, 225, 245), 14)
        else:
            ui.text("Lore: ???", (364, 144), (130, 122, 150), 15)
            ui.text(f"Defeat {goal - kills} more to uncover it.", (364, 158), (130, 122, 150), 15, fit=256)
        if ui.button((14, 170, 80, 20), "Back", size=15) or pygame.K_ESCAPE in keys:
            self.bestiary_open = False

    def collection_view(self, keys):
        ui, h = self.ui, self.hero
        s = ui.s
        s.fill((22, 18, 36))
        ui.panel((60, 4, 520, 192))
        got = sum(bool(f(h)) for _, _, f in COLLECTION)
        ui.text("COLLECTION", (76, 9), (255, 220, 120), 20)
        ui.text(f"{got}/{len(COLLECTION)} found", (564, 12), (190, 180, 215), 15, "topright")
        rows, vis = (len(COLLECTION) + 1) // 2, 4
        step = (pygame.K_DOWN in keys) - (pygame.K_UP in keys)
        self.coll_row = max(0, min(max(0, rows - vis), getattr(self, "coll_row", 0) - ui.wheel + step))
        for i, (name, hint, found) in enumerate(COLLECTION):
            row = i // 2 - self.coll_row
            if not 0 <= row < vis:
                continue
            x, y = 74 + (i % 2) * 248, 34 + row * 32
            ok = bool(found(h))
            r = pygame.Rect(x, y, 238, 30)
            ui.panel(r, (44, 34, 66) if ok else (24, 20, 38))
            if ok:
                pygame.draw.circle(s, (255, 220, 120), (x + 15, y + 15), 7)
                pygame.draw.circle(s, (255, 245, 190), (x + 15, y + 15), 7, 1)
            else:
                pygame.draw.circle(s, (60, 54, 76), (x + 15, y + 15), 7)
                ui.text("?", (x + 15, y + 9), (130, 122, 150), 15, "center")
            ui.text(name if ok else "???", (x + 30, y + 3), (240, 235, 250) if ok else (130, 122, 150), 16, fit=202)
            ui.text(hint if ok else "Not found yet.", (x + 30, y + 16), (170, 160, 195) if ok else (110, 104, 128), 13, fit=202)
        scrollbar(s, 571, 34, vis * 32 - 4, self.coll_row, vis, rows)
        if ui.button((270, 168, 100, 18), "Back [Esc]", size=15) or pygame.K_ESCAPE in keys:
            self.collection_open = False

    def skill_view(self):
        """Full-height overlay with a pannable tree: drag with the mouse or use the arrow keys."""
        ui, h = self.ui, self.hero
        s = ui.s
        area = pygame.Rect(0, 44, W, 296)
        s.fill((20, 15, 34), (0, 20, W, H - 20))
        held = pygame.key.get_pressed()
        if ui.wheel:
            self.szoom = max(0.55, min(1.6, self.szoom * 1.12 ** ui.wheel))
        z = self.szoom
        px, py = self.pan
        px += (held[pygame.K_RIGHT] - held[pygame.K_LEFT]) * 260 * self.dt / z
        py += (held[pygame.K_DOWN] - held[pygame.K_UP]) * 260 * self.dt / z
        if self.grab and ui.down:
            px -= (ui.mouse[0] - self.grab[0]) / z
            py -= (ui.mouse[1] - self.grab[1]) / z
            self.grab = ui.mouse
        else:
            self.grab = None
        px, py = self.pan = [max(-420, min(420, px)), max(-570, min(340, py))]

        def at(pos):
            return (int((pos[0] - px) * z + area.centerx), int((pos[1] - py) * z + area.centery))
        s.set_clip(area)
        for i in range(110):                       # parallax stars
            s.set_at((int(i * 131 - px * .3) % W, 44 + int(i * 71 - py * .3) % 296), (90, 75, 130))
        seen = {k for k in SKILLS if h.skill_seen(k)}
        for key, sk in SKILLS.items():
            for need in sk[5]:
                if key not in seen or need not in seen:
                    continue
                lit = need in h.skills and key in h.skills
                col = SKILL_COLORS[sk[2]] if lit else (150, 135, 175) if need in h.skills else (60, 52, 80)
                pygame.draw.line(s, col, at(SKILLS[need][4]), at(sk[4]), max(1, round((4 if lit else 2) * z)))
        hovered = None
        for key, (name, short, branch, tier, pos, needs, _, desc) in SKILLS.items():
            owned, ready = key in h.skills, h.skill_ready(key)
            afford = ready and h.skill_points >= tier
            col = SKILL_COLORS[branch]
            size = round((36 if key == "shield" or short == "MAX" else 30) * z)
            r = pygame.Rect(0, 0, size, size)
            r.center = at(pos)
            if key not in seen or not area.contains(r.inflate(14, 14)):
                continue
            over = ui.over(r)
            if afford:
                g = int(4 + math.sin(self.t * 5) * 2)
                pygame.draw.rect(s, col, r.inflate(g * 2, g * 2), 1, border_radius=8)
            fill = tuple(max(20, c // 2) for c in col) if owned else (50, 42, 74) if ready else (28, 24, 40)
            ui.panel(r.inflate(2, 2) if over else r, fill, col if owned or ready else (85, 78, 105))
            if short == "MAX":
                pygame.draw.rect(s, col, r.inflate(6, 6), 1, border_radius=5)
            ui.text(short, r.center, (255, 255, 255) if owned else (225, 215, 240) if ready else (115, 108, 135), max(11, round(15 * z)), "center")
            if not owned:
                badge = (r.right + 1, r.bottom + 1)
                pygame.draw.circle(s, (20, 16, 28), badge, max(4, round(6 * z)))
                ui.text(str(tier), badge, (255, 225, 120) if afford else (140, 130, 150), max(10, round(13 * z)), "center")
            if over:
                hovered = key
                missing = needs and not any(n in h.skills for n in needs)
                if owned:
                    state = "Learned"
                elif afford:
                    state = f"Cost {tier}  -  click to learn"
                elif ready:
                    state = f"Cost {tier}  -  need more points"
                elif branch in SHARD_LINES and SHARD_LINES[branch] not in h.shards:
                    state = "Locked: claim this crown shard first"
                elif missing:
                    state = "Locked: learn " + " or ".join(SKILLS[n][0] for n in needs)
                else:
                    more = TIER_GATE.get(tier, 0) - h.other_branches(branch)
                    state = f"Locked: learn {more} more skill(s) on other paths"
                ui.tip = [name, desc, state]
        for branch, (dx, dy) in BRANCH_DIR.items():       # names sit just past the furthest visible skill
            reach = max((math.hypot(*SKILLS[k][4]) for k in seen if SKILLS[k][2] == branch), default=0)
            if not reach:
                continue
            x, y = at((dx * (reach + 54), dy * (reach + 54)))
            if area.contains((x - 34, y - 9, 68, 18)):
                ui.text(branch.upper(), (x, y), SKILL_COLORS[branch], 20, "center")
        for branch, shard in SHARD_LINES.items():
            if shard not in h.shards:
                continue
            x, y = at(((shard - 1) * 100, -396))
            if area.contains((x - 40, y - 24, 80, 34)):
                draw_shard(s, x, y - 14, shard, shard in h.shards, 8)
                ui.text(branch.upper(), (x, y + 3), SKILL_COLORS[branch], 15, "center")
        s.set_clip(None)
        ui.text(f"SKILL POINTS: {h.skill_points}", (320, 32), (255, 220, 120), 21, "center")
        where = " Crown paths: far up." if h.shards else ""
        ui.text(f"Drag/arrows/wheel to look.{where} Cost 3 needs {TIER_GATE[3]} skills elsewhere, 4 needs {TIER_GATE[4]}.", (8, 346), (180, 170, 205), 14, "midleft", 500)
        armed = self.confirm == "respec"
        r = pygame.Rect(512, 342, 124, 17)
        pressed = ui.button(r, "Confirm respec" if armed else f"Respec: {h.respec_cost()} scrap",
                            bool(h.skills) and h.scrap_bar >= h.respec_cost(), size=14)
        if ui.over(r):
            ui.tip = ["Respec", "Refund every skill point.", f"Costs forge scrap: you have {h.scrap_bar}."]
        if pressed:
            if armed and h.respec():
                self.confirm = None
                self.say("Skills reset. Spend them again!")
                self.gear_changed()
                self.save()
            else:
                self.confirm = "respec"
        elif ui.click:
            self.confirm = None
            if hovered and h.learn(hovered):
                self.say(f"Learned {SKILLS[hovered][0]}!", 1.2)
                self.gear_changed()
            elif not hovered and area.collidepoint(ui.mouse):
                self.grab = ui.mouse
        if pressed or hovered:
            ui.click = False
    # ---------- always-visible bottom half ----------
    def item_rects(self):
        h = self.hero
        out = [(pygame.Rect(90 + (i % 4) * 32, 242 + (i // 4) * 32, 28, 28), h.gear[s], s) for i, s in enumerate(SLOTS)]
        out += [(pygame.Rect(329 + (i % 10) * 31, 239 + (i // 10) * 29, 26, 26),
                 h.bag[i] if i < len(h.bag) else None, None) for i in range(BAG_SIZE)]
        return out

    def bottom(self):
        ui, h = self.ui, self.hero
        ui.s.fill((14, 10, 24), (0, VIEW.bottom, W, H - VIEW.bottom))   # wipe last frame's popups
        ui.panel((2, 222, 314, 134))
        ui.panel((321, 222, 317, 134))
        ui.text("GEAR", (10, 228), (255, 220, 120))
        label = f"LOOT {len(h.bag)}/{BAG_SIZE}" + (f"  (+{len(h.waiting)} waiting)" if h.waiting else "")
        ui.text(label, (330, 227), (255, 220, 120), 15)
        ui.text(f"[{self.key_name('equip')}] equip  [{self.key_name('scrap')}] scrap (hold)", (630, 227), (170, 160, 190), 15, "topright")
        img = hero_sprite(h.look, h.gear, 3)
        ui.s.blit(img, (6, 244))
        st = h.stats()
        ui.text(f"Power {h.power(st)}", (46, 342), (255, 220, 120), 15, "center")
        for i, (key, info) in enumerate(ATTRS.items()):
            y = 233 + i * 17
            val = f"{st[key]:.2f}" if key == "aspd" else f"{st[key]}"
            ui.text(info[1], (226, y), (200, 190, 215), 15)
            ui.text(val, (308, y), size=15, anchor="topright")
            if ui.over((224, y - 2, 88, 15)):
                ui.tip = [f"{info[0]} {val}", info[3]]
        ui.text("SHARD POWERS", (152, 312), (200, 180, 220), 14, "center")
        for i in range(3):
            r = pygame.Rect(106 + i * 34, 321, 28, 31)
            owned = i in h.shards
            b = self.battle
            spent = bool(b and not b.over and i in b.used)
            live = owned and not spent
            pygame.draw.rect(ui.s, (44, 44, 48) if spent else (24, 20, 38), r)
            pygame.draw.rect(ui.s, SHARD_COLORS[i] if live else (80, 72, 100), r, 1)
            draw_power(ui.s, r.centerx, r.y + 12, i, live)
            ui.text(str(i + 1), (r.centerx, r.bottom - 5), (255, 255, 255) if live else (120, 110, 140), 13, "center")
            if ui.over(r) and spent:
                ui.tip = [ABILITIES[i][0], "Spent. It returns next battle."]
            elif ui.over(r):
                ui.tip = ([ABILITIES[i][0], ABILITIES[i][2], f"Press {i + 1} in battle, once per battle."] if owned
                          else ["Empty shard slot", "Claim a crown shard to fill it."])
        for rect, item, slot in self.item_rects():
            locked = slot and not item and not h.slot_open(slot)
            if ui.slot(rect, item, h.fav, self.t, item is not None and item is self.sel,
                       SLOT_NAMES[slot][1] if slot and not locked else ""):
                if item:
                    self.hovered = item
                    if ui.click:
                        self.sel, ui.click = item, False
                elif slot:
                    ui.tip = (["Locked"] if locked
                              else [f"Empty {SLOT_NAMES[slot][0].lower()} slot"])
            if locked:
                cx, cy = rect.center
                pygame.draw.arc(ui.s, (110, 100, 130), (cx - 4, cy - 8, 9, 12), 0, math.pi, 2)
                pygame.draw.rect(ui.s, (110, 100, 130), (cx - 6, cy - 3, 13, 10), border_radius=2)

    def card_lines(self, item):
        worn = self.hero.gear[item["slot"]]
        return set(item["stats"]) | set(worn["stats"] if worn else {})

    def item_card(self, item, r, pinned):
        ui, h = self.ui, self.hero
        worn = h.gear[item["slot"]] is item
        old = None if worn else h.gear[item["slot"]]
        mx, split = r.x + 10, r.x + 180          # stats on the left, the verdict on the right
        ui.panel(r, (22, 18, 34), RARITIES[item["rarity"]][1])
        ui.text(item["name"], (mx, r.y + 7), RARITIES[item["rarity"]][1], 18, fit=r.w - 20)
        sub = "Equipped" if worn else f"vs {old['name']}" if old else f"vs empty {SLOT_NAMES[item['slot']][0].lower()} slot"
        ui.text(sub, (mx, r.y + 21), (160, 150, 180), 15, fit=r.w - 20)
        y = r.y + 34
        order = [k for stat in ATTRS for k in (stat, stat + "_pct")]

        def delta(d, right, yy, fmt="{:+.0f}"):
            col = (110, 230, 110) if d > 0.05 else (240, 100, 100) if d < -0.05 else (150, 150, 160)
            ui.text(fmt.format(d), (right, yy), col, 15, "topright")
        if not worn:
            cur, alt, shown = h.stats(), h.stats({**h.gear, item["slot"]: item}), set()
        for k in sorted(self.card_lines(item) if not worn else item["stats"], key=order.index):
            new, prev = item["stats"].get(k, 0), old["stats"].get(k, 0) if old else 0
            line = (stat_text(k, new) if k in item["stats"] else
                    f"{ATTRS[k.replace('_pct', '')][0]}{' %' if k.endswith('_pct') else ''}: none")
            ui.text(line, (mx, y), (255, 215, 130) if k.endswith("_pct") else (235, 232, 220), 15, fit=126)
            attr = k.replace("_pct", "")
            if not worn and attr not in shown:       # one number per stat: what you would really gain or lose
                shown.add(attr)
                if attr == "aspd":
                    delta(alt[attr] - cur[attr], split - 8, y, "{:+.2f}")
                else:
                    delta(alt[attr] - cur[attr], split - 8, y)
            y += 11
        cx = (split + r.right) // 2
        yy = r.y + 34
        if not worn:
            d, verdict, col = h.compare(item)
            pygame.draw.line(ui.s, (70, 60, 95), (split, yy), (split, yy + 62))
            for label, value, fmt in zip(("Eff. DPS", "Eff. Health", "Loot luck"), d, ("{:+.1f}", "{:+.0f}", "{:+.1f}%")):
                ui.text(label, (split + 7, yy), (180, 200, 240), 15)
                delta(value, r.right - 8, yy, fmt)
                yy += 11
            ui.text(verdict, (cx, yy + 10), col, 22, "center")
            yy += 25
        ui.text(f"Scrap value: {scrap_value(item)}", (cx, yy + 5), (200, 175, 130), 14, "center")
        if item["rarity"] >= 3:
            lines = FLAVOR[item["slot"]]
            ui.text(f'"{lines[item["uid"] % len(lines)]}"', (r.centerx, r.bottom - (35 if pinned else 11)),
                    (215, 195, 240), 15, "center", r.w - 20)
        if pinned:
            by = r.bottom - 24
            if worn:
                if ui.button((mx, by, 110, 19), "Unequip [U]"):
                    self.do_unequip(item)
            elif ui.button((mx, by, 78, 19), f"Equip [{self.key_name('equip')}]"):
                self.do_equip(item)
            elif ui.button((mx + 85, by, 78, 19), f"Scrap [{self.key_name('scrap')}]"):
                self.do_scrap(item)
            if ui.button((r.right - 30, by, 20, 19), "x"):
                self.sel = None

    def card_rect(self, item, pinned):
        """Sits beside the item's slot, down in the inventory, so the view above stays clear."""
        slot = next((r for r, i, _ in self.item_rects() if i is item), None)
        if slot is None:
            return None
        worn = self.hero.gear[item["slot"]] is item
        n = len(item["stats"]) if worn else len(self.card_lines(item))
        h = 34 + max(n * 11 + 2, 14 if worn else 70) + (28 if pinned else 4) + (12 if item["rarity"] >= 3 else 0)
        w = CARD_W
        x = slot.right + 6 if slot.right + w + 8 <= W else max(2, slot.left - w - 6)
        y = max(VIEW.bottom + 2, min(H - h - 2, slot.centery - h // 2))
        return pygame.Rect(x, min(y, H - h - 2), w, h)

    def play(self, keys):
        ui, h = self.ui, self.hero
        full = ui.s
        self.save_t += self.dt
        if self.save_t >= AUTOSAVE_SECONDS:
            self.save()
        if self.sel and self.card_rect(self.sel, True) is None:
            self.sel = None
        if self.battle:
            before = self.battle.over
            self.battle.update(self.dt)
            if not before and self.battle.over:
                if self.battle.new_shard is not None:
                    self.celebrate, self.celebrate_t = self.battle.new_shard, 4.5
                self.tally(self.battle)
                self.save()
        if pygame.K_ESCAPE in keys and self.sel:     # Esc closes the item card first
            self.sel = None
            keys = keys - {pygame.K_ESCAPE}
        if self.binding:
            keys = self.capture(keys)
        for tab, _ in TABS:
            if self.binds[tab] in keys:
                self.open_tab(tab)
        if self.binds["auto"] in keys:
            self.set_auto(0 if self.auto == 1 else 1)           # retry on, then off
        if self.binds["next"] in keys:
            self.set_auto(0 if self.auto == 2 else 2)           # next on, then off
        for bind, attr in (("achv", "achv_open"), ("best", "bestiary_open"), ("coll", "collection_open")):
            if self.binds[bind] in keys and self.state == "play":
                if getattr(self, attr) and self.tab == "settings":
                    self.open_tab(getattr(self, "achv_prev", "map"))       # press again: back where you were
                else:
                    if self.tab != "settings":
                        self.achv_prev = self.tab
                    self.open_tab("settings")
                    setattr(self, attr, True)
        if self.tab == "skill":
            self.sel, self.hovered = None, None
            self.top_bar()
            if self.tab == "skill":
                self.skill_view()
            if pygame.K_ESCAPE in keys:
                self.open_tab("map")
            if self.celebrate is not None:
                self.celebration()
            return
        pinned_rect = self.card_rect(self.sel, True) if self.sel else None
        ui.block = pinned_rect
        self.hovered = None
        self.top_bar()
        ui.s = full.subsurface(VIEW)
        screen_mouse, screen_block = ui.mouse, ui.block
        ui.mouse = (screen_mouse[0], screen_mouse[1] - VIEW.y)
        ui.block = screen_block.move(0, -VIEW.y) if screen_block else None
        mouse = ui.mouse if not (ui.block and ui.block.collidepoint(ui.mouse)) else (-99, -99)
        if self.tab == "attr":
            self.attr_view(keys)
        elif self.tab == "forge":
            self.forge_view(keys)
        elif self.tab == "settings":
            if self.achv_open:
                self.achievements_view(keys)
            elif self.bestiary_open:
                self.bestiary_view(keys)
            elif self.collection_open:
                self.collection_view(keys)
            elif self.controls:
                self.controls_view(keys)
            else:
                self.settings_view()
        elif self.battle:
            self.battle_view(keys, mouse)
        else:
            self.map_zoomed(keys, mouse)
        ui.s, ui.mouse, ui.block = full, screen_mouse, screen_block
        b = self.battle
        flight = b.jewel if b and self.tab == "map" else None
        if flight and flight[2] < JEWEL_TIME:
            x0, y0, age, i = flight
            y0 += VIEW.y
            if age < 0.5:                          # pops out of the crown
                x, y, size = x0, y0 - math.sin(age / 0.5 * math.pi * 0.7) * 34, 9 + age * 14
            else:                                  # then sails to the tracker
                k = ((age - 0.5) / (JEWEL_TIME - 0.5)) ** 2
                top = y0 - 28
                tx, ty, ts = (320, 100, 30) if flight[3] != 3 else (586 + i * 18, 10, 7)   # the claim panel, or the tracker
                x, y, size = x0 + (tx - x0) * k, top + (ty - top) * k, 16 + (ts - 16) * k
            gems = (0, 1, 2) if flight[3] == 3 else (flight[3],)
            for i in gems:
                gx = x
                if len(gems) > 1:                  # the Monarch's three fan out on their way home
                    if age >= 0.5:
                        gx = x0 + (586 + i * 18 - x0) * k
                    gx += (i - 1) * 40 * math.sin(min(1, age / JEWEL_TIME) * math.pi)
                for n in range(10):
                    a = age * 7 + n * math.tau / 10
                    pygame.draw.line(full, SHARD_COLORS[i],
                                     (gx + math.cos(a) * size, y + math.sin(a) * size),
                                     (gx + math.cos(a) * size * 1.8, y + math.sin(a) * size * 1.8))
                draw_shard(full, gx, y, i, True, size)
        self.bottom()
        # keybinds act on the hovered item, else the pinned one
        item = self.hovered or self.sel
        self.hold = self.hold + self.dt if pygame.key.get_pressed()[self.binds["scrap"]] else 0.0
        if self.hold > 0.35 and self.hovered and self.hovered in h_bag(self) \
                and self.hero.compare(self.hovered)[1] in ("WORSE", "SAME"):     # hold to keep scrapping the junk
            self.hold -= 0.1
            self.do_scrap(self.hovered)
        if item:
            if self.binds["equip"] in keys:
                self.do_equip(item)
            elif self.binds["scrap"] in keys:
                self.do_scrap(item)
            elif pygame.K_u in keys:
                self.do_unequip(item)
        ui.block = None
        hov = self.hovered
        show_hover = hov and hov is not self.sel and self.card_rect(hov, False)
        if self.sel and self.card_rect(self.sel, True) and not show_hover:     # one card at a time
            self.item_card(self.sel, self.card_rect(self.sel, True), True)
        if show_hover:
            self.item_card(hov, self.card_rect(hov, False), False)
        if show_hover or self.sel:
            ui.tip = None
        self.achv_t -= self.dt
        if self.achv_t <= 0:
            self.achv_t = 0.5
            self.grant_secrets()
            self.check_achievements()
        self.toast()
        if self.celebrate is not None:
            self.celebration()

    def celebration(self):
        ui, i = self.ui, self.celebrate
        self.celebrate_t -= self.dt
        age = 4.5 - self.celebrate_t
        veil = _cache.get("veil2") or _cache.setdefault("veil2", pygame.Surface((W, H)))
        veil.set_alpha(150)
        ui.s.blit(veil, (0, 0))
        ui.panel((110, 40, 420, 184), (28, 18, 48))
        k = max(0, min(1, (age - 3.0) / 1.0))     # the shard flies to the tracker
        x, y = 320 + (586 + i * 18 - 320) * k, 100 + (10 - 100) * k
        for j in range(12):
            a = self.t * 1.5 + j * math.pi / 6
            pygame.draw.line(ui.s, SHARD_COLORS[i], (x + math.cos(a) * 24, y + math.sin(a) * 24),
                             (x + math.cos(a) * (36 + j % 3 * 8), y + math.sin(a) * (36 + j % 3 * 8)))
        draw_shard(ui.s, x, y, i, True, 30 - 22 * k)
        ui.text(f"CROWN SHARD CLAIMED  {len(self.hero.shards)}/3", (320, 158), (255, 225, 120), 28, "center")
        ui.text(f"New ability: press {i + 1} for {ABILITIES[i][0]}", (320, 182), SHARD_COLORS[i], 18, "center")
        nxt = i + 1 if len(self.hero.shards) < 3 else 3
        ui.text(REGIONS[nxt][5], (320, 205), anchor="center", fit=400)
        if self.celebrate_t <= 0:
            self.celebrate = None
            self.reveal, self.reveal_t = i + 1, 0.0
            self.open_tab("map")
            if f"shard{i}" not in self.hero.seen:
                self.play_scene(f"shard{i}")

    END_LEN = 6.3            # seconds of the Monarch dissolving after the player moves on

    def crown_scene(self):
        """Ending. 0-2s: the crown lifts and shatters as his beam fails (his middle turns to vapor); then "NO!";
        on Space he swings, his arm turns to vapor (2s) and he slowly dissolves (10s)."""
        ui = self.ui
        s = ui.s
        d = pygame.draw
        T = self.t - self.end0
        S = (self.t - self.end_s0) * 2 if self.end_s0 is not None else -1.0       # swing, vapor and dissolve play at double speed
        s.fill((16, 8, 34))
        for i in range(90):
            s.set_at(((i * 97) % W, int(i * 53 - self.t * (6 + i % 20)) % H), (200, 190, 240))
        cx, base = 430, 300
        hx, hy_ = 130, 300                                           # the hero's feet
        shatter = 1.6
        # --- triumph: golden light behind the hero once the crown breaks
        if T > shatter:
            glow = min(1.0, (T - shatter) / 1.0)
            for i in range(16):
                a = self.t * .25 + i * math.tau / 16
                d.line(s, (255, 226, 130), (hx, hy_ - 44), (hx + math.cos(a) * 190 * glow, hy_ - 44 + math.sin(a) * 190 * glow), 1)
            for rr, aa in ((74, 14), (54, 18), (34, 22)):
                s.blit(soft_circle(rr, (255, 236, 160), int(aa * glow)), (hx - rr, hy_ - 44 - rr))
        hero = hero_sprite(self.hero.look, self.hero.gear, 3)
        s.blit(hero, hero.get_rect(midbottom=(hx, hy_)))
        # --- the Monarch
        swinging = S >= 0
        charge = min(1.0, T / shatter) if not swinging else 0.0
        arm_k = max(0.0, min(1.0, (S - 1.0) / 1.0)) if swinging else 0.0
        body_k = max(0.0, min(1.0, (S - 2.0) / 10.0)) if swinging else 0.0
        mouth = min(1.0, max(0.0, (S - .9) / .6)) if swinging else (1.0 if T > shatter + .2 else 0.0)
        img = monarch_image(self.t, .2 + .8 * charge if not swinging else .1, 0, 3 if (T > shatter or swinging) else 1, 0, False,
                            {"hands": not swinging, "crown": False, "mouth": mouth})
        big = pygame.transform.scale(img, (228, 186))
        shake = random.randint(-2, 2) if (T > shatter and not swinging) else 0
        r = big.get_rect(midbottom=(cx + shake, base + math.sin(self.t * 1.4) * 3))
        mid = (r.centerx, r.y + int(r.h * .72))
        hole = 0.0 if T < shatter else min(1.0, (T - shatter) / .5)
        if swinging:
            hole = 1.0
        for y in range(0, r.h, 3):                                   # strips let the body fade away in pieces
            dist = abs(y + r.y - mid[1]) / r.h
            alpha = 1.0
            if hole:                                                 # his midsection is gone
                alpha = min(alpha, max(0.0, (dist - .09 * hole) * 14))
            if body_k:
                alpha = min(alpha, max(0.0, (dist - body_k * 1.15) * 7))
            if alpha > 0.02:
                strip = big.subsurface((0, y, r.w, min(3, r.h - y))).copy()
                strip.set_alpha(int(255 * alpha))
                s.blit(strip, (r.x + int(math.sin(self.t * 9 + y * .3) * 2 * (body_k > 0)), r.y + y))
        if swinging:
            # his floating gauntlet is the hand: it lifts, strikes, then turns to smoke before the rest of him
            wind = min(1.0, S / .8)
            sw = max(0.0, min(1.0, (S - .8) / .5))
            hx0, hy0 = r.right - 5, r.y + 108
            px = hx0 + 8 * wind - 78 * sw
            py = hy0 - 52 * wind + 64 * sw + math.sin(self.t * 3) * 3 * (1 - sw)
            fade = max(0.0, 1 - arm_k * 1.4) * max(0.0, 1 - body_k * 3)
            if fade > 0:
                g = pygame.Surface((30, 36), pygame.SRCALPHA)
                d.circle(g, (96, 58, 140), (15, 12), 11)
                d.circle(g, (62, 36, 98), (17, 14), 6)
                for dx in (-6, 0, 6):
                    d.line(g, (226, 186, 82), (15 + dx, 20), (15 + dx, 34), 3)
                g.set_alpha(int(255 * fade))
                s.blit(g, (int(px) - 15, int(py) - 12))
            if arm_k > 0:
                draw_vapor(s, px, py + 6, 10 + 36 * arm_k, self.t, .3 + .7 * arm_k, 40)
        # --- failed charge: orb swells, sight line, then the middle of him turns to vapor
        if not swinging:
            if T < shatter + .3:
                core = 4 + int(14 * charge)
                d.circle(s, (190, 130, 255), mid, core, 2)
                d.circle(s, (255, 230, 255), mid, max(1, core - 6))
                if T < shatter:
                    for i in range(14):
                        a = self.t * 3 + i * math.tau / 14
                        rr = 60 * (1 - (self.t * 1.6 + i * .21) % 1)
                        s.fill((220, 170, 255), (int(mid[0] + math.cos(a) * rr), int(mid[1] + math.sin(a) * rr), 2, 2))
                    if int(self.t * 14) % 2:
                        d.line(s, (255, 60, 90), mid, (hx + 10, hy_ - 44), 1)
            if hole:
                draw_vapor(s, mid[0], mid[1], 34 + 24 * hole, self.t, .9 * hole, 60)
        elif body_k > 0:
            for hh in range(3):
                draw_vapor(s, cx, mid[1] - body_k * 40, 40 + 60 * body_k, self.t + hh, min(1.0, .5 + body_k) * (1.0 - max(0, body_k - .8) * 3), 80)
        # --- the crown: lifts, cracks, shatters, and the jewels fly to the hero
        if T < shatter:
            k = T / shatter
            ccx, ccy = cx, 150 - int(80 * k)
            sh_ = int(math.sin(T * 50) * k * 3)
            img = crown_image(4)
            s.blit(img, img.get_rect(center=(ccx + sh_, ccy)))
            if k > .4:
                crack = [(ccx + 1, ccy - 22), (ccx - 5, ccy - 11), (ccx + 3, ccy - 2), (ccx - 3, ccy + 8)]
                d.lines(s, (255, 255, 255), False, crack[:max(2, int(len(crack) * k + 1))], 2)
        else:
            dt = T - shatter
            ccx, ccy = cx, 70
            for i in range(18):
                a = i * 2.4 + .5
                v = 50 + (i * 29) % 80
                x, y = ccx + math.cos(a) * v * dt, ccy + math.sin(a) * v * dt * .6 + 140 * dt * dt
                if y < H:
                    rr = dt * 7 + i
                    d.polygon(s, (235, 195, 85) if i % 3 else (255, 235, 150),
                              [(x + math.cos(rr) * 6, y + math.sin(rr) * 6), (x + math.cos(rr + 2.2) * 5, y + math.sin(rr + 2.2) * 5),
                               (x + math.cos(rr + 4) * 4, y + math.sin(rr + 4) * 4)])
            for i in range(3):                                      # the jewels race to the hero and circle him
                k = min(1.0, dt / 1.2)
                a = self.t * 2.2 + i * math.tau / 3
                tx, ty = hx + math.cos(a) * 42, hy_ - 52 + math.sin(a) * 14
                x, y = ccx + (tx - ccx) * k, ccy + (ty - ccy) * k - math.sin(k * math.pi) * 40
                draw_shard(s, x, y, i, True, 12)
        if 1.6 <= T < 2.2:                                           # one white flash for it all
            fl = pygame.Surface((W, H))
            fl.fill((255, 255, 255))
            fl.set_alpha(int(255 * (1 - (T - shatter) / .6)))
            s.blit(fl, (0, 0))
        # --- "NO!"
        if S < 0 and T > shatter + .6:
            ui.panel((8, 276, 624, 76), (24, 18, 40))
            ui.panel((18, 282, 64, 64), (44, 34, 66))
            draw_portrait(ui.s, pygame.Rect(18, 282, 64, 64), "Hollow Monarch", self.t, self.hero)
            ui.text("Hollow Monarch", (92, 284), SPEAKERS["Hollow Monarch"], 20)
            ui.text("NO!"[:int((T - shatter - .6) * 12)], (92, 308), (255, 240, 250), 30)
            if int(self.t * 3) % 2:
                ui.text("Space or click >", (620, 340), (180, 170, 210), 15, "bottomright")

    def ending(self, keys):
        ui = self.ui
        T = self.t - self.end0
        if self.end_s0 is None or self.t - self.end_s0 < self.END_LEN:
            self.crown_scene()
            ui.text("Skip [Tab]", (632, 4), (170, 160, 200), 14, "topright")
            if pygame.K_TAB in keys:
                self.end_s0 = self.t - self.END_LEN
            elif self.end_s0 is None and T > 2.4 and (ui.click or keys & {pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER}):
                self.end_s0 = self.t
                ui.click = False
            return
        ui.s.fill((18, 8, 38))
        for i in range(120):
            ui.s.set_at(((i * 97) % W, int(i * 53 - self.t * (10 + i % 30)) % H), (220, 200, 255))
        for i in range(3):
            draw_shard(ui.s, 296 + i * 24, 54 + math.sin(self.t * 2 + i) * 4, i, True, 18)
        for i, line in enumerate(ENDING):
            ui.text(line, (320, 98 + i * 22), (255, 235, 180), 24, "center")
        img = hero_sprite(self.hero.look, self.hero.gear, 3)
        ui.s.blit(img, img.get_rect(center=(320, 272)))
        if ui.button((250, 322, 140, 24), "Keep playing"):
            self.battle = None
            self.go("play")
            self.save()

    def frame(self, dt, keys):
        ui = self.ui
        self.t += dt
        self.dt = dt
        ui.tip, ui.block, ui.fixed_tip = None, None, False
        if self.state == "play":
            if "ending" in self.hero.seen and "crown_relic" not in self.hero.seen and not self.battle:
                self.hero.seen.add("crown_relic")           # the crown re-forms as a relic (also for saves that already won)
                self.hero.give(crown_relic())
                self.say("You received The Triune Crown (Relic)!", 4.0)
                self.save()
            self.play(keys)
            b = self.battle
            if b and b.node == FINAL_NODE and b.over == "VICTORY" and "ending" not in self.hero.seen:
                self.hero.seen.add("ending")
                self.battle = None
                self.celebrate = None
                self.go("ending")
                self.save()
        else:
            getattr(self, self.state)(keys)
        if self.popup_t > 0:
            self.popup_t -= dt
            w = ui.font(17).size(self.popup)[0] + 30
            if self.state == "play":     # covers the level/crown strip, never other content
                r = pygame.Rect(334, 0, 305, 20)
            else:
                r = pygame.Rect(320 - min(w, 600) // 2, 334 if self.state == "title" else 0, min(w, 600), 20)
            ui.panel(r, (70, 48, 30))
            ui.text(self.popup, r.center, (255, 230, 140), 17, "center", r.w - 12)
        ui.draw_tip()
        if self.fade > 0:
            veil = _cache.get("veil") or _cache.setdefault("veil", pygame.Surface((W, H)))
            veil.set_alpha(int(255 * self.fade))
            ui.s.blit(veil, (0, 0))
            self.fade -= dt * 4
        if self.brightness < 1:
            v = int(255 * self.brightness)
            ui.s.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
        elif self.brightness > 1:
            v = int((self.brightness - 1) * 130)
            ui.s.fill((v, v, v), special_flags=pygame.BLEND_RGB_ADD)


# pygbag sizes its canvas before the game has opened a window, which leaves a square. This keeps it 16:9.
WEB_FIT = """
(function () {
  var c = document.getElementById('canvas') || document.querySelector('canvas');
  function fit() {
    var k = Math.min(window.innerWidth / %d, window.innerHeight / %d);
    var w = Math.floor(%d * k), h = Math.floor(%d * k);
    var css = {position: 'fixed', width: w + 'px', height: h + 'px', left: Math.floor((window.innerWidth - w) / 2) + 'px',
               top: Math.floor((window.innerHeight - h) / 2) + 'px', right: 'auto', bottom: 'auto', margin: '0',
               padding: '0', border: '0', transform: 'none', 'max-width': 'none', 'max-height': 'none',
               'image-rendering': 'pixelated'};
    for (var key in css) if (c.style.getPropertyValue(key) !== css[key]) c.style.setProperty(key, css[key], 'important');
    document.body.style.background = '#000';
    document.body.style.overflow = 'hidden';
  }
  fit();
  window.addEventListener('resize', fit);
  document.addEventListener('fullscreenchange', fit);
  setInterval(fit, 300);
})();
""" % (W * 2, H * 2, W * 2, H * 2)


async def main():
    pygame.init()
    pygame.display.set_mode((W * 2, H * 2), 0 if Storage.web else pygame.RESIZABLE)
    if Storage.web:
        try:
            import platform
            platform.window.eval(WEB_FIT)
        except Exception as error:
            print("Canvas fit failed:", error)
    pygame.display.set_caption("The Triune Crown")
    screen = pygame.Surface((W, H))
    game = Game(screen)
    clock = pygame.time.Clock()
    leaving = [getattr(pygame, n) for n in ("WINDOWFOCUSLOST", "WINDOWMINIMIZED", "WINDOWCLOSE") if hasattr(pygame, n)]
    running = True
    try:
        while running:
            dt = min(clock.tick(60) / 1000, 0.05)
            window = pygame.display.get_surface()
            ww, wh = window.get_size()
            scale = min(ww / W, wh / H)
            size = (max(1, int(W * scale)), max(1, int(H * scale)))
            off = ((ww - size[0]) // 2, (wh - size[1]) // 2)

            def to_game(p):
                return ((p[0] - off[0]) * W // size[0], (p[1] - off[1]) * H // size[1])
            ui, keys = game.ui, set()
            clicked, wheel = None, 0
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type in leaving:
                    game.save()
                elif ev.type == pygame.KEYDOWN:
                    keys.add(ev.key)
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    clicked = to_game(ev.pos)
                elif ev.type == pygame.MOUSEWHEEL:
                    wheel += ev.y
            ui.mouse = clicked or to_game(pygame.mouse.get_pos())
            ui.click = clicked is not None
            ui.wheel = wheel
            ui.down = pygame.mouse.get_pressed()[0]
            game.frame(dt, keys)
            window.fill((0, 0, 0))
            window.blit(pygame.transform.scale(screen, size), off)
            pygame.display.flip()
            await asyncio.sleep(0)
    finally:
        game.save()       # closing the window (or a crash) never loses progress
        pygame.quit()


if __name__ == "__main__":
    asyncio.run(main())
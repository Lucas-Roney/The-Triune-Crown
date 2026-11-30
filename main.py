"""THE TRIUNE CROWN.  Run: python -m main   (needs pygame or pygame-ce)"""
import asyncio
import math
import random

import pygame

W, H = 640, 360
VIEW = pygame.Rect(0, 20, 640, 200)       # top area: map / battle / tabs

# ===================== DATA (edit content here) =====================
ARMOR_K = 120                 # armor reduction = armor / (armor + K)
CRIT_MULT = 1.75
POINTS_PER_LEVEL = 3
WAVE_HEAL = 0.3               # fraction of Max Life restored between waves
BAG_SIZE = 40
BASE = {"life": 100, "dmg": 7, "armor": 0, "aspd": 1.0, "crit": 5}   # bare fists, no gear
ATTRS = {"life": ("Max Life", 14), "dmg": ("Damage", 2),
         "armor": ("Armor", 4), "aspd": ("Attack Speed %", 3)}
SLOTS = ["weapon", "offhand", "armor", "ring"]
ITEM_BASES = {  # slot: (kinds, main stat, base value)
    "weapon": (["Sword", "Axe", "Spear"], "dmg", 4),
    "offhand": (["Buckler", "Kite Shield", "Ward"], "armor", 6),
    "armor": (["Jerkin", "Mail", "Plate"], "life", 24),
    "ring": (["Band", "Signet", "Loop"], "crit", 3),
}
MATERIALS = [(1, "Wooden", (150, 105, 65)), (4, "Iron", (140, 145, 160)),
             (9, "Steel", (195, 205, 220)), (15, "Sunforged", (235, 200, 120))]  # min item level
RARITIES = [  # name, colour, power, extra stats, scrap value
    ("Normal", (185, 185, 190), 1.0, 0, 5),
    ("Uncommon", (90, 215, 100), 1.2, 1, 10),
    ("Rare", (80, 145, 255), 1.45, 2, 20),
    ("Epic", (180, 95, 240), 1.8, 3, 40),
    ("Royal", (255, 200, 50), 2.25, 3, 80),
    ("Mythical", (235, 60, 60), 2.8, 4, 160),     # not dropping yet
    ("Holy", (255, 255, 255), 3.5, 4, 320),       # not dropping yet
]
AFFIXES = {"life": 14, "dmg": 2, "armor": 4, "aspd": 5, "crit": 3, "life_pct": 5, "dmg_pct": 5}
STAT_NAMES = {"life": "Max Life", "dmg": "Damage", "armor": "Armor", "aspd": "Atk Speed %",
              "crit": "Crit %", "life_pct": "Max Life %", "dmg_pct": "Damage %"}
ENEMIES = {  # hp, dmg, seconds per attack, xp, art, behaviour, scale, recolour
    "slime":  dict(name="Moss Slime", hp=26, dmg=5, delay=2.0, xp=6, art="slime"),
    "wolf":   dict(name="Pack Wolf", hp=18, dmg=4, delay=1.4, xp=5, art="wolf", scale=0.9),
    "shaman": dict(name="Bog Shaman", hp=30, dmg=3, delay=2.8, xp=10, art="shaman", ai="healer"),
    "ogre":   dict(name="Ogre Brute", hp=70, dmg=14, delay=4.0, xp=18, art="ogre", ai="heavy", scale=1.3),
    "thorn":  dict(name="The Thorn King", hp=210, dmg=17, delay=3.4, xp=60, art="ogre", ai="heavy", scale=1.8, boss=("wolf", "wolf"),
                   tint={"o": (90, 130, 60), "b": (80, 55, 35), "B": (55, 38, 28)}),
    "magma":  dict(name="Magma Blob", hp=30, dmg=6, delay=2.0, xp=7, art="slime", tint={"g": (240, 120, 40), "G": (160, 50, 30)}),
    "hound":  dict(name="Cinder Hound", hp=20, dmg=5, delay=1.2, xp=6, art="wolf", scale=0.9, tint={"s": (170, 75, 55), "S": (105, 40, 40)}),
    "cultist": dict(name="Ash Cultist", hp=32, dmg=4, delay=2.6, xp=11, art="shaman", ai="healer", tint={"p": (210, 80, 50), "P": (130, 40, 40)}),
    "golem":  dict(name="Basalt Golem", hp=90, dmg=16, delay=4.2, xp=20, art="ogre", ai="heavy", scale=1.35, tint={"o": (95, 85, 95), "b": (230, 110, 40)}),
    "tyrant": dict(name="Ember Tyrant", hp=250, dmg=19, delay=3.2, xp=80, art="ogre", ai="heavy", scale=1.85, boss=("hound", "cultist"),
                   tint={"o": (200, 70, 50), "b": (90, 30, 30), "B": (60, 20, 20)}),
    "frost":  dict(name="Rime Slime", hp=34, dmg=6, delay=2.0, xp=8, art="slime", tint={"g": (140, 210, 245), "G": (75, 130, 190)}),
    "snow":   dict(name="Snow Wolf", hp=23, dmg=5, delay=1.2, xp=7, art="wolf", scale=0.9, tint={"s": (225, 235, 245), "S": (150, 170, 200)}),
    "witch":  dict(name="Ice Witch", hp=36, dmg=5, delay=2.5, xp=12, art="shaman", ai="healer", tint={"p": (90, 170, 220), "P": (50, 90, 160)}),
    "yeti":   dict(name="Yeti", hp=100, dmg=18, delay=4.0, xp=22, art="ogre", ai="heavy", scale=1.4, tint={"o": (220, 230, 240), "b": (140, 160, 190)}),
    "queen":  dict(name="The Frost Queen", hp=280, dmg=17, delay=2.8, xp=100, art="shaman", ai="heavy", scale=2.0, boss=("snow", "witch"),
                   tint={"p": (180, 220, 255), "P": (80, 110, 190)}),
    "monarch": dict(name="The Hollow Monarch", hp=420, dmg=22, delay=3.0, xp=200, art="shaman", ai="heavy", scale=2.2, boss=("golem", "witch"),
                    tint={"p": (90, 60, 130), "P": (35, 20, 60), "y": (255, 255, 255)}),
}
DROP_TABLE = [  # from item level: weights for Normal, Uncommon, Rare, Epic, Royal
    (1, (100,)), (3, (90, 10)), (4, (80, 20)), (5, (70, 26, 4)), (7, (55, 33, 12)),
    (9, (44, 35, 18, 3)), (12, (32, 34, 25, 9)), (14, (25, 32, 28, 12, 3)), (19, (10, 22, 33, 25, 10)),
]
REGION_X = [0, 495, 930, 1380, 1600]      # map borders between regions
SKILL_POINT_EVERY = 3                      # bonus skill point every N levels (+1 per first clear)
SHIELD_COST = 0.15                         # Energy Shield: Max Life given up
SHIELD_SIZE = 0.35                         # shield strength as a share of Max Life
SKILL_COLORS = {"Core": (190, 120, 255), "Might": (240, 95, 80), "Guard": (90, 160, 255),
                "Tempo": (250, 205, 70), "Arcane": (80, 225, 200)}
SKILLS = {  # id: (name, short label, branch, cost, position, needs any of, effects, description)
    "shield": ("Energy Shield", "ES", "Core", 1, (320, 188), (), {},
               "Lose 15% Max Life. Gain a shield that blocks special attacks. Refills each wave."),
    # Might: up and right
    "m1": ("Strong Arm", "+8", "Might", 1, (372, 146), ("shield",), {"dmg": 8}, "+8 Damage."),
    "m2": ("Brute Force", "+20", "Might", 2, (432, 142), ("m1",), {"dmg": 20}, "+20 Damage."),
    "m3": ("Keen Eye", "Crt", "Might", 1, (384, 94), ("m1",), {"crit": 10}, "+10% Crit chance."),
    "m4": ("Deadly Aim", "x2+", "Might", 2, (440, 68), ("m3",), {"critx": 0.75}, "Crits deal x2.5 instead of x1.75."),
    "m5": ("Titan Grip", "+50", "Might", 3, (498, 130), ("m2",), {"dmg": 50}, "+50 Damage."),
    "m6": ("Executioner", "Exe", "Might", 3, (556, 90), ("m4", "m5"), {"execute": 1}, "+60% damage to enemies below 30% health."),
    # Guard: up and left
    "g1": ("Thick Skin", "10%", "Guard", 1, (268, 146), ("shield",), {"armor_pct": 10, "armor": 5}, "+5 Armor and +10% Armor."),
    "g2": ("Iron Body", "HP", "Guard", 2, (208, 142), ("g1",), {"life": 120}, "+120 Max Life."),
    "g3": ("Thorns", "Thn", "Guard", 2, (256, 94), ("g1",), {"thorns": 0.5}, "Attackers take back 50% of the damage they deal."),
    "g4": ("Bulwark", "25%", "Guard", 2, (142, 130), ("g2",), {"armor_pct": 25}, "+25% Armor."),
    "g5": ("Giant's Blood", "HP+", "Guard", 3, (84, 90), ("g4",), {"life_pct": 25}, "+25% Max Life."),
    "g6": ("Second Wind", "2nd", "Guard", 3, (200, 68), ("g3", "g2"), {"wind": 1}, "Once per battle, below 30% health: heal 40%."),
    # Tempo: down and right
    "t1": ("Quick Hands", "Spd", "Tempo", 1, (372, 230), ("shield",), {"aspd": 10}, "+10% Attack Speed."),
    "t2": ("Double Strike", "x2", "Tempo", 2, (434, 238), ("t1",), {"every": 3}, "Every 3rd attack hits twice."),
    "t3": ("Frenzy", "Frz", "Tempo", 2, (388, 284), ("t1",), {"frenzy": 1}, "After a kill, +40% Attack Speed for 4 seconds."),
    "t4": ("Cleave", "All", "Tempo", 3, (500, 214), ("t2",), {"cleave": 1}, "Every 4th attack also hits all other enemies for 60%."),
    "t5": ("Lightning Pace", "Spd+", "Tempo", 2, (456, 316), ("t3",), {"aspd": 20}, "+20% Attack Speed."),
    "t6": ("Flurry", "x2+", "Tempo", 3, (556, 270), ("t4", "t5"), {"every": -1}, "Every 2nd attack hits twice."),
    # Arcane: down and left
    "a1": ("Dense Field", "ES+", "Arcane", 1, (268, 230), ("shield",), {"shield_pct": 50}, "Energy Shield is 50% stronger."),
    "a2": ("Feedback", "Zap", "Arcane", 2, (206, 238), ("a1",), {"feedback": 1}, "Damage your shield blocks is thrown back at the attacker, doubled."),
    "a3": ("Recharge", "Rgn", "Arcane", 2, (252, 284), ("a1",), {"recharge": 0.05}, "Shield restores 5% of itself every second."),
    "a4": ("Leech", "Lch", "Arcane", 3, (140, 214), ("a2",), {"leech": 0.08}, "Heal for 8% of the damage you deal."),
    "a5": ("Pure Ward", "Free", "Arcane", 3, (184, 316), ("a3",), {"free": 1}, "Energy Shield no longer costs any Max Life."),
    "a6": ("Aegis", "ES++", "Arcane", 3, (84, 270), ("a4", "a5"), {"shield_pct": 100}, "Energy Shield is another 100% stronger."),
}
REGIONS = [  # name, sky top, sky low, ground, ground far, story
    ("Verdant March", (55, 75, 135), (120, 180, 210), (70, 135, 75), (45, 90, 62), "The first shard sleeps beneath the Thorn King's roots."),
    ("Ember Wastes", (80, 35, 60), (225, 120, 80), (150, 90, 60), (100, 55, 50), "Ash falls where the Tyrant hoards the second shard."),
    ("Frostveil", (35, 45, 95), (150, 185, 225), (200, 215, 230), (140, 165, 200), "The Queen keeps the last shard frozen to her brow."),
    ("Ascension", (20, 8, 45), (130, 90, 170), (110, 90, 150), (60, 45, 100), "The crown is whole. A final throne waits above the sky."),
]
# id: name, region, map position, enemy power multiplier, item level, required node, waves
NODES = [
    ("Training Yard", 0, (45, 150), 0.7, 1, None, [["slime"], ["slime", "slime"]]),
    ("Mossy Gate", 0, (115, 110), 1.3, 2, None, [["slime", "slime"], ["wolf", "wolf", "wolf"], ["ogre", "slime"]]),
    ("Wolf Run", 0, (190, 150), 1.94, 3, 1, [["wolf", "wolf"], ["wolf", "wolf", "wolf"], ["wolf", "shaman", "wolf"]]),
    ("Bog Hollow", 0, (265, 105), 2.69, 4, 2, [["slime", "shaman"], ["shaman", "slime", "slime"], ["ogre", "shaman"]]),
    ("Ogre Bridge", 0, (350, 140), 3.69, 5, 3, [["ogre"], ["wolf", "ogre", "wolf"], ["ogre", "shaman", "ogre"]]),
    ("Thorn Throne", 0, (435, 100), 4.52, 6, 4, [["wolf", "shaman", "wolf"], ["thorn"]]),
    ("Cinder Pass", 1, (550, 140), 6.29, 7, 5, [["magma", "magma"], ["hound", "hound", "hound"], ["golem", "magma"]]),
    ("Ash Chapel", 1, (625, 95), 8.1, 8, 6, [["cultist", "magma"], ["hound", "cultist", "hound"], ["cultist", "golem", "cultist"]]),
    ("Lava Ford", 1, (700, 150), 10.3, 9, 7, [["magma", "magma", "magma"], ["golem", "hound"], ["golem", "cultist", "magma"]]),
    ("Obsidian Gate", 1, (785, 110), 12.9, 10, 8, [["hound", "hound", "hound"], ["golem", "cultist"], ["golem", "cultist", "golem"]]),
    ("Tyrant's Forge", 1, (865, 126), 14.9, 11, 9, [["hound", "cultist", "hound"], ["tyrant"]]),
    ("White Road", 2, (985, 110), 19.0, 12, 10, [["frost", "frost"], ["snow", "snow", "snow"], ["yeti", "frost"]]),
    ("Glass Lake", 2, (1060, 150), 23.4, 13, 11, [["witch", "frost"], ["snow", "witch", "snow"], ["witch", "yeti", "witch"]]),
    ("Howling Peak", 2, (1140, 95), 28.4, 14, 12, [["snow", "snow", "snow"], ["yeti", "snow"], ["yeti", "witch", "snow"]]),
    ("Rime Keep", 2, (1220, 135), 31.0, 15, 13, [["frost", "witch", "frost"], ["yeti", "witch"], ["yeti", "witch", "yeti"]]),
    ("Frozen Court", 2, (1300, 105), 34.8, 16, 14, [["snow", "witch", "snow"], ["queen"]]),
    ("The Sky Throne", 3, (1490, 85), 30.0, 19, 15, [["golem", "witch", "golem"], ["thorn"], ["tyrant"], ["monarch"]]),
]
SHARD_NODES = {5: 0, 10: 1, 15: 2}   # node id -> crown shard
SHARD_COLORS = [(80, 220, 120), (240, 90, 60), (110, 180, 255)]
FINAL_NODE = 16
MAP_W = 1600
FORGE_REWARDS = [  # kind, argument, label, weight
    ("items", "armor", "5 Chestplates", 3), ("items", "weapon", "5 Weapons", 2),
    ("items", "offhand", "5 Shields", 2), ("items", "ring", "5 Rings", 2),
    ("attr", 1, "1 Attribute Point", 4), ("skill", 1, "1 Skill Point", 3),
]
LOOK_OPTIONS = {  # label: list of (name, colour)
    "Hair": [("Brown", (110, 70, 40)), ("Black", (40, 32, 40)), ("Blond", (235, 200, 100)),
             ("Red", (180, 65, 40)), ("White", (225, 225, 230)), ("Blue", (70, 100, 190))],
    "Hat": [("None", None), ("Cap", None), ("Hood", None), ("Wizard", None), ("Straw", None)],
    "Hat Color": [("Red", (190, 55, 60)), ("Green", (65, 140, 75)), ("Blue", (60, 95, 180)),
                  ("Purple", (125, 70, 160)), ("Black", (50, 45, 60)), ("Tan", (200, 170, 105))],
    "Shirt": [("Red", (170, 55, 60)), ("Green", (70, 130, 80)), ("Blue", (65, 100, 175)),
              ("Purple", (120, 75, 150)), ("White", (215, 210, 200)), ("Black", (60, 55, 70))],
    "Pants": [("Brown", (105, 75, 50)), ("Gray", (100, 100, 115)), ("Blue", (50, 70, 125)),
              ("Black", (45, 40, 52)), ("Green", (65, 95, 60)), ("Tan", (170, 145, 100))],
    "Favorite": [("Green", (60, 230, 100)), ("Red", (245, 65, 75)), ("Blue", (70, 150, 255)),
                 ("Purple", (190, 90, 255)), ("Gold", (255, 205, 55)), ("Pink", (255, 115, 190)), ("Cyan", (70, 235, 235))],
}
INTRO = ["The Triune Crown lies shattered.", "Three guardians hold its shards.", "You have nothing but your fists."]
ENDING = ["Three shards become one.", "The Hollow Monarch falls.", "The crown is forged, and you rise", "beyond the sky.", "", "THE END  -  thanks for playing"]

# ===================== PIXEL ART =====================
PAL = {"k": (20, 16, 28), "g": (92, 180, 90), "G": (52, 118, 70), "w": (240, 240, 230),
       "s": (150, 155, 170), "S": (90, 94, 115), "b": (150, 100, 60), "B": (95, 62, 45),
       "r": (200, 60, 60), "y": (250, 205, 70), "p": (140, 90, 180),
       "P": (85, 55, 120), "f": (232, 180, 140), "o": (170, 140, 90)}
SPRITES = {
    "slime": ["................", "................", "......kkkk......", "....kkggggkk....",
              "...kgwwggggggk..", "..kgwggggggggGk.", "..kggkkgggkkgGk.", ".kgggkkgggkkggGk",
              ".kggggggggggggGk", ".kGggggkkkgggGGk", "..kGGGGGGGGGGGk.", "...kkkkkkkkkkk.."],
    "wolf": ["................", ".kk.............", ".ksk..kk........", ".ksskksk........",
             ".ksssssk......kk", "kssrssskkkkkkksk", "kssssssssssssSk.", ".kwwksssssssssk.",
             "..kkksSSSSSssSk.", "....kSk.kSkkSSk.", "....kSk.kSk.kSk.", "....kk..kk..kk.."],
    "shaman": ["......kkk.....y.", ".....kPPPk...yyy", "....kPpppPk...y.", "...kPpppppPk..b.",
               "...kpkkkkkpk..b.", "...kpkykykpk..b.", "...kpkkkkkpk.kfb", "..kPpppppppPkkb.",
               "..kppPppppPppkb.", ".kpppPppppPpp.b.", ".kPPPPPPPPPPPkb.", ".kkkkkkkkkkkkkb."],
    "ogre": ["....kkkkkk......", "...kooooook.....", "..kokkookkok..kk", "..koryooryok.kBk",
             "..koooooooook.kbk", ".kkowkkkkwokkkbk", "kooookkkkoooobk.", "koBooooooooBoook",
             "kook.bBBBBbkkook", ".kk.kBBBBBBk.kk.", "....kook.kook...", "...kkkk..kkkk..."],
}
GLYPHS = {
    "T": "11111 00100 00100 00100 00100 00100 00100", "H": "10001 10001 10001 11111 10001 10001 10001",
    "E": "11111 10000 10000 11110 10000 10000 11111", "R": "11110 10001 10001 11110 10100 10010 10001",
    "I": "11111 00100 00100 00100 00100 00100 11111", "U": "10001 10001 10001 10001 10001 10001 01110",
    "N": "10001 11001 11001 10101 10011 10011 10001", "C": "01111 10000 10000 10000 10000 10000 01111",
    "O": "01110 10001 10001 10001 10001 10001 01110", "W": "10001 10001 10001 10101 10101 11011 10001",
}
_cache = {}


def shade(c, d):
    return tuple(max(0, min(255, v + d)) for v in c)


def enemy_sprite(kind, scale, flash=False):
    key = ("enemy", kind, round(scale, 2), flash)
    if key not in _cache:
        d = ENEMIES[kind]
        rows, pal = SPRITES[d["art"]], {**PAL, **d.get("tint", {})}
        s = pygame.Surface((max(map(len, rows)), len(rows)), pygame.SRCALPHA)
        for y, row in enumerate(rows):
            for x, c in enumerate(row):
                if c in pal:
                    s.set_at((x, y), (255, 255, 255) if flash else pal[c])
        _cache[key] = pygame.transform.scale(s, (int(s.get_width() * scale), int(s.get_height() * scale)))
    return _cache[key]


def material(level):
    return [m for m in MATERIALS if level >= m[0]][-1]


def hero_sprite(look, gear, scale, flash=False):
    """Layered back / three-quarter view; equipped gear is visible."""
    col = {k: v[look[k]][1] for k, v in LOOK_OPTIONS.items()}
    gkey = tuple((s, i["kind"], i["ilvl"], i["rarity"]) if i else None for s, i in gear.items())
    key = ("hero", tuple(look.values()), gkey, scale, flash)
    if key in _cache:
        return _cache[key]
    s = pygame.Surface((26, 28), pygame.SRCALPHA)
    fav, skin, boot = col["Favorite"], PAL["f"], (80, 52, 40)

    def r(c, x, y, w=1, h=1):
        pygame.draw.rect(s, c, (x, y, w, h))
    for x in (9, 14):
        r(col["Pants"], x, 20, 3, 5)
        r(boot, x, 25, 4, 2)
    r(shade(col["Pants"], -25), 9, 19, 8, 2)
    r(col["Shirt"], 8, 12, 10, 8)
    r(shade(col["Shirt"], -30), 8, 18, 10, 1)
    for x in (6, 18):
        r(col["Shirt"], x, 13, 2, 4)
        r(skin, x, 17, 2, 3)
    armor = gear.get("armor")
    if armor:
        m = material(armor["ilvl"])[2]
        r(m, 8, 12, 10, 7)
        r(shade(m, 35), 9, 13, 2, 5)
        r(fav, 8, 18, 10, 1)
        r(fav, 12, 13, 2, 4)
        if armor["kind"] != "Jerkin":
            r(m, 6, 12, 3, 3)
            r(m, 17, 12, 3, 3)
        for x in (6, 8, 17, 19):          # bristles in favourite colour
            r(fav, x, 10 + (x in (8, 17)), 1, 2)
    r(skin, 9, 5, 8, 7)
    r(col["Hair"], 9, 4, 7, 6)
    r(col["Hair"], 8, 6, 1, 5)
    r(col["Hair"], 10, 10, 3, 1)
    r(PAL["k"], 16, 7)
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
    w = gear.get("weapon")
    if w:
        m = material(w["ilvl"])[2]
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
        r(skin, 19, 17, 3, 2)
    o = gear.get("offhand")
    if o:
        m = material(o["ilvl"])[2]
        pts = [(1, 12), (8, 12), (8, 18), (4, 23), (1, 18)]
        if o["kind"] == "Buckler":
            pygame.draw.circle(s, m, (5, 17), 4)
        elif o["kind"] == "Ward":
            pygame.draw.polygon(s, m, [(5, 11), (9, 17), (5, 23), (1, 17)])
        else:
            pygame.draw.polygon(s, m, pts)
        r(fav, 4, 15, 2, 5)
        r(fav, 3, 16, 4, 2)
    if gear.get("ring"):
        r(fav, 19, 19)
    mask = pygame.mask.from_surface(s)
    out = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        out.blit(mask.to_surface(setcolor=PAL["k"], unsetcolor=(0, 0, 0, 0)), (dx, dy))
    out.blit(s, (0, 0))
    if flash:
        out = pygame.mask.from_surface(out).to_surface(setcolor=(255, 255, 255), unsetcolor=(0, 0, 0, 0))
    if len(_cache) > 900:
        _cache.clear()
    _cache[key] = pygame.transform.scale(out, (26 * scale, 28 * scale))
    return _cache[key]


def item_icon(item, fav):
    key = ("icon", item["slot"], item["kind"], item["ilvl"], item["rarity"], fav)
    if key not in _cache:
        s = pygame.Surface((18, 18), pygame.SRCALPHA)
        d, m, wood = pygame.draw, material(item["ilvl"])[2], (120, 80, 50)
        hi, kind, slot = shade(m, 50), item["kind"], item["slot"]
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
        elif slot == "offhand":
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
        elif slot == "armor":
            pts = [(2, 4), (6, 3), (9, 5), (12, 3), (16, 4), (15, 9), (13, 9), (13, 16), (5, 16), (5, 9), (3, 9)]
            d.polygon(s, m, pts)
            d.polygon(s, hi, pts, 1)
            d.line(s, fav, (6, 14), (12, 14), 2)
            d.line(s, fav, (9, 7), (9, 12), 2)
            if kind != "Jerkin":
                for x in (3, 5, 13, 15):
                    d.line(s, fav, (x, 0), (x, 3))
        else:
            d.circle(s, m, (9, 11), 6, 2 if kind == "Band" else 3)
            if kind == "Loop":
                d.circle(s, hi, (9, 11), 4, 1)
            d.circle(s, fav, (9, 5), 3)
            s.set_at((8, 4), (255, 255, 255))
        _cache[key] = s
    return _cache[key]


def backdrop(region):
    key = ("bg", region)
    if key not in _cache:
        _, top, low, ground, far = REGIONS[region][:5]
        s = pygame.Surface(VIEW.size)
        for y in range(80):
            pygame.draw.line(s, [top[i] + (low[i] - top[i]) * y // 80 for i in range(3)], (0, y), (W, y))
        rng = random.Random(region + 3)
        for x in range(-60, W, 85):
            h = rng.randrange(28, 62)
            pygame.draw.polygon(s, shade(far, 15), [(x, 80), (x + 65, 80 - h), (x + 140, 80)])
            if region == 2:
                pygame.draw.polygon(s, (240, 245, 255), [(x + 48, 80 - h * 3 // 4), (x + 65, 80 - h), (x + 84, 80 - h * 3 // 4)])
        for y in range(80, 200):
            pygame.draw.line(s, [far[i] + (ground[i] - far[i]) * (y - 80) // 120 for i in range(3)], (0, y), (W, y))
        for _ in range(340):
            x, y = rng.randrange(W), rng.randrange(84, 200)
            pygame.draw.line(s, shade(ground, 28), (x, y), (x, y - 1 - (y - 80) // 45))
        pygame.draw.ellipse(s, shade(ground, -22), (318, 64, 314, 94))
        pygame.draw.ellipse(s, shade(ground, -28), (40, 160, 190, 42))
        _cache[key] = s
    return _cache[key]


def world_map(visible):
    """visible: number of regions revealed; the others are grey and unexplored."""
    key = ("map", visible)
    if key not in _cache:
        if "map_full" not in _cache:
            _cache["map_full"] = paint_map()
        s = _cache["map_full"].copy()
        for reg in range(visible, 3):
            x0, x1 = REGION_X[reg], REGION_X[reg + 1]
            rng = random.Random(reg + 40)
            s.fill((78, 78, 88), (x0, 0, x1 - x0, VIEW.h))
            for _ in range(700):
                g = rng.choice((64, 70, 86, 94))
                pygame.draw.ellipse(s, (g, g, g + 10), (rng.randrange(x0, x1 - 22), rng.randrange(-5, VIEW.h), rng.randrange(8, 22), rng.randrange(4, 10)))
            cx = x0 + (150 if reg == 1 else 210)
            pygame.draw.arc(s, (190, 190, 200), (cx - 13, 62, 26, 36), 0, math.pi, 4)
            pygame.draw.rect(s, (190, 190, 200), (cx - 20, 79, 40, 30), border_radius=4)
            pygame.draw.rect(s, (60, 60, 70), (cx - 3, 87, 6, 13))
        _cache[key] = s
    return _cache[key]


def paint_map():
    rng = random.Random(9)
    s = pygame.Surface((MAP_W, VIEW.h))
    bounds = REGION_X
    for reg, region in enumerate(REGIONS):
        x0, x1, ground = bounds[reg], bounds[reg + 1], region[3] if reg < 3 else region[1]
        s.fill(ground, (x0, 0, x1 - x0, VIEW.h))
        for _ in range((x1 - x0) * 2):            # painted blotches, feathered across borders
            x, y = rng.randrange(x0 - 8, x1), rng.randrange(VIEW.h)
            pygame.draw.ellipse(s, shade(ground, rng.choice((-14, -7, 8, 14))), (x, y, rng.randrange(5, 18), rng.randrange(3, 8)))
    for x, y in [(rng.randrange(MAP_W), rng.randrange(12, 195)) for _ in range(520)]:
        reg = sum(x >= b for b in bounds[1:4])
        if any(abs(x - n[2][0]) < 24 and abs(y - n[2][1]) < 28 for n in NODES):
            continue
        if reg == 0:      # pine
            pygame.draw.rect(s, (80, 55, 35), (x - 1, y, 3, 5))
            pygame.draw.polygon(s, (35, 90, 55), [(x - 7, y + 1), (x, y - 11), (x + 7, y + 1)])
            pygame.draw.line(s, (80, 140, 75), (x - 4, y - 2), (x, y - 10))
        elif reg == 1:    # rocks and lava cracks
            pygame.draw.polygon(s, (85, 50, 50), [(x - 8, y), (x - 2, y - 9), (x + 7, y)])
            if x % 3 == 0:
                pygame.draw.lines(s, (250, 130, 40), False, [(x, y + 3), (x + 7, y + 6), (x + 12, y + 3)], 2)
        elif reg == 2:    # snowy peaks
            pygame.draw.polygon(s, (110, 135, 180), [(x - 10, y), (x, y - 14), (x + 10, y)])
            pygame.draw.polygon(s, (245, 250, 255), [(x - 4, y - 8), (x, y - 14), (x + 4, y - 8)])
        else:             # stars and clouds
            if x % 4:
                s.set_at((x, y), (240, 230, 255))
            else:
                pygame.draw.ellipse(s, (170, 140, 210), (x, y, 22, 7))
    return s


def draw_shard(s, x, y, i, owned, size=8):
    pts = [(x, y - size), (x + size * 0.6, y), (x, y + size), (x - size * 0.6, y)]
    pygame.draw.polygon(s, SHARD_COLORS[i] if owned else (55, 48, 70), pts)
    pygame.draw.polygon(s, (255, 235, 150) if owned else (110, 100, 130), pts, 1)


# ===================== UI TOOLKIT =====================
class UI:
    def __init__(self, screen):
        self.s = screen
        self.fonts, self.texts, self.hover = {}, {}, {}
        self.mouse, self.click, self.down, self.tip = (0, 0), False, False, None
        self.block = None      # rect of a floating panel that swallows input underneath

    def over(self, rect):
        r = pygame.Rect(rect)
        return r.collidepoint(self.mouse) and not (self.block and self.block.collidepoint(self.mouse))

    def font(self, size):
        if size not in self.fonts:
            self.fonts[size] = pygame.font.Font(None, size)
        return self.fonts[size]

    def text(self, msg, pos, color=(235, 232, 220), size=16, anchor="topleft"):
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

    def button(self, rect, label, enabled=True, active=False):
        r = pygame.Rect(rect)
        over = enabled and self.over(r)
        k = tuple(r)
        h = self.hover[k] = self.hover.get(k, 0) * 0.75 + (0.25 if over or active else 0)
        press = 1 if over and self.down else 0
        fill = (int(70 + 60 * h), int(52 + 35 * h), int(90 + 20 * h)) if enabled else (50, 48, 56)
        self.panel(r.move(press, press), fill, (255, 220, 120) if over or active else (150, 120, 80))
        self.text(label, (r.centerx + press, r.centery + press),
                  (240, 235, 220) if enabled else (125, 120, 125), anchor="center")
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

    def draw_tip(self):
        if not self.tip:
            return
        w = max(self.font(16).size(t)[0] for t in self.tip) + 14
        h = len(self.tip) * 12 + 10
        x = min(self.mouse[0] + 10, W - w - 4)
        y = self.mouse[1] + 12 if self.mouse[1] + 12 + h < H else self.mouse[1] - h - 4
        self.panel((x, y, w, h), (22, 18, 34))
        for i, line in enumerate(self.tip):
            self.text(line, (x + 7, y + 6 + i * 12))


# ===================== ITEMS, FORGE AND HERO =====================
def drop_weights(level):
    return [w for lvl, w in DROP_TABLE if level >= lvl][-1]


def make_item(level, slot=None, rarity=None):
    if rarity is None:
        weights = drop_weights(level)
        rarity = random.choices(range(len(weights)), weights)[0]
    slot = slot or random.choice(SLOTS)
    kinds, main, base = ITEM_BASES[slot]
    kind = random.choice(kinds)
    power = RARITIES[rarity][2] * (1 + 0.22 * (level - 1))
    stats = {main: max(1, round(base * power * random.uniform(0.85, 1.15)))}
    for k in random.sample([a for a in AFFIXES if a != main], RARITIES[rarity][3]):
        grow = 1 if k.endswith("pct") or k in ("aspd", "crit") else 1 + 0.15 * (level - 1)
        stats[k] = max(1, round(AFFIXES[k] * random.uniform(0.7, 1.2) * grow))
    return {"slot": slot, "kind": kind, "ilvl": level, "rarity": rarity, "stats": stats,
            "name": f"{RARITIES[rarity][0]} {material(level)[1]} {kind}"}


def scrap_value(item):
    return round(RARITIES[item["rarity"]][4] * (1 + 0.08 * (item["ilvl"] - 1)))


class Hero:
    def __init__(self):
        self.look = {k: 0 for k in LOOK_OPTIONS}
        self.level, self.xp, self.points, self.skill_points = 1, 0, 0, 0
        self.skills = set()
        self.spent = {k: 0 for k in ATTRS}
        self.gear = {s: None for s in SLOTS}
        self.bag, self.waiting = [], []
        self.cleared, self.shards = set(), set()
        self.scrap_bar, self.fills = 0, 0
        self.reward = FORGE_REWARDS[0]

    @property
    def fav(self):
        return LOOK_OPTIONS["Favorite"][self.look["Favorite"]][1]

    def xp_need(self):
        return 24 + (self.level - 1) * 16 + (self.level - 1) ** 2 * 2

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
        if n == FINAL_NODE:
            return len(self.shards) == 3
        return req is None or req in self.cleared

    def visible_regions(self):
        return min(4, 1 + len(self.shards)) if len(self.shards) < 3 else 4

    def skill_ready(self, key):
        needs = SKILLS[key][5]
        return key not in self.skills and (not needs or any(n in self.skills for n in needs))

    def learn(self, key):
        if self.skill_ready(key) and self.skill_points >= SKILLS[key][3]:
            self.skill_points -= SKILLS[key][3]
            self.skills.add(key)
            return True
        return False

    def bonus(self, effect, skills=None):
        return sum(SKILLS[k][6].get(effect, 0) for k in (self.skills if skills is None else skills))

    def drop_level(self):
        return max([NODES[n][4] for n in self.cleared] + [1])

    def give(self, item):
        (self.bag if len(self.bag) < BAG_SIZE else self.waiting).append(item)

    def refill(self):
        while self.waiting and len(self.bag) < BAG_SIZE:
            self.bag.append(self.waiting.pop(0))

    def stats(self, gear=None, extra=None):
        gear = gear or self.gear
        total = {k: self.bonus(k) for k in AFFIXES}
        for item in gear.values():
            for k, v in (item["stats"] if item else {}).items():
                total[k] += v
        pts = {k: self.spent[k] + (1 if extra == k else 0) for k in ATTRS}
        s = {k: BASE[k] + pts[k] * ATTRS[k][1] + total[k] for k in ("life", "dmg", "armor")}
        s["life"] = round(s["life"] * (1 + total["life_pct"] / 100))
        s["dmg"] = round(s["dmg"] * (1 + total["dmg_pct"] / 100))
        s["armor"] = round(s["armor"] * (1 + self.bonus("armor_pct") / 100))
        s["aspd"] = BASE["aspd"] * (1 + (pts["aspd"] * ATTRS["aspd"][1] + total["aspd"]) / 100)
        s["crit"] = min(100, BASE["crit"] + total["crit"])
        s["critx"] = CRIT_MULT + self.bonus("critx")
        s["every"] = 2 if "t6" in self.skills else 3 if "t2" in self.skills else 0
        s["shield"] = 0
        if "shield" in self.skills:
            s["shield"] = round(s["life"] * SHIELD_SIZE * (1 + self.bonus("shield_pct") / 100))
            if not self.bonus("free"):
                s["life"] = round(s["life"] * (1 - SHIELD_COST))
        s["reduce"] = s["armor"] / (s["armor"] + ARMOR_K)
        s["dps"] = s["dmg"] * s["aspd"] * (1 + s["crit"] / 100 * (s["critx"] - 1))
        if s["every"]:
            s["dps"] *= 1 + 1 / s["every"]
        if self.bonus("execute"):
            s["dps"] *= 1.18
        s["ehp"] = s["life"] / (1 - s["reduce"]) + s["shield"] * 0.8
        return s

    def compare(self, item):
        old, new = self.stats(), self.stats({**self.gear, item["slot"]: item})
        dd, de = new["dps"] - old["dps"], new["ehp"] - old["ehp"]
        if dd > -0.01 and de > -0.01 and (dd > 0.01 or de > 0.01):
            return dd, de, "BETTER", (110, 230, 110)
        if dd < 0.01 and de < 0.01:
            return dd, de, "WORSE" if dd < -0.01 or de < -0.01 else "SAME", (240, 100, 100)
        return dd, de, "MIXED", (250, 210, 90)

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

    def forge_goal(self):
        return 40 + 18 * self.fills

    def scrap(self, item):
        """Feed the forge; returns the labels of any rewards earned."""
        self.bag.remove(item)
        self.scrap_bar += scrap_value(item)
        earned = []
        while self.scrap_bar >= self.forge_goal():
            self.scrap_bar -= self.forge_goal()
            self.fills += 1
            kind, arg, label, _ = self.reward
            earned.append(label)
            if kind == "attr":
                self.points += arg
            elif kind == "skill":
                self.skill_points += arg
            else:
                lvl = self.drop_level()
                for _ in range(5):
                    self.give(make_item(lvl, arg))
            self.reward = random.choices(FORGE_REWARDS, [r[3] for r in FORGE_REWARDS])[0]
        self.refill()
        return earned


# ===================== BATTLE =====================
class Enemy:
    def __init__(self, kind, spot, scaling):
        self.kind, self.d = kind, ENEMIES[kind]
        self.max = self.hp = round(self.d["hp"] * scaling)
        self.dmg = self.d["dmg"] * scaling
        self.spot = spot
        self.x, self.y, depth = Battle.SPOTS[spot]
        self.scale = depth * self.d.get("scale", 1) * 3
        self.delay = self.d["delay"]
        self.timer = random.uniform(0.2, 0.8) * self.delay
        self.phase = 1
        self.flash = self.recoil = self.lunge = self.fade = 0.0

    def rect(self):
        return enemy_sprite(self.kind, self.scale).get_rect(midbottom=(self.x, self.y))


class Battle:
    SPOTS = [(475, 139, 1.0), (406, 107, 0.8), (544, 105, 0.78)]  # x, ground y, depth (view coords)

    def __init__(self, hero, node):
        self.hero, self.node = hero, node
        self.name, self.region, _, self.scaling, self.ilvl, _, self.waves = NODES[node]
        self.st = hero.stats()
        self.hp = self.st["life"]
        self.wave, self.enemies, self.target = -1, [], None
        self.timer = self.lunge = self.flash = self.shake = self.t = 0.0
        self.floats, self.parts, self.loot = [], [], []
        self.xp = self.ups = 0
        self.over, self.end_t, self.new_shard = None, 0.0, None
        self.swings, self.frenzy, self.winded, self.first_clear = 0, 0.0, False, False
        self.next_wave()

    def refresh(self):
        frac = self.hp / self.st["life"]
        self.st = self.hero.stats()
        self.hp = max(1, round(frac * self.st["life"]))
        self.shield = min(self.shield, self.st["shield"])

    def next_wave(self):
        self.wave += 1
        if self.wave:
            self.hp = min(self.st["life"], self.hp + round(self.st["life"] * WAVE_HEAL))
        self.t, self.target = 0.0, None
        self.shield = self.st["shield"]
        self.enemies = [Enemy(k, i, self.scaling) for i, k in enumerate(self.waves[self.wave])]

    def living(self):
        return [e for e in self.enemies if e.hp > 0]

    def number(self, x, y, msg, color, size=18):
        self.floats.append([x + random.randint(-8, 8), y, msg, color, size, 1.0])

    def click(self, pos):
        for e in sorted(self.living(), key=lambda e: -e.y):
            if e.rect().inflate(8, 8).collidepoint(pos):
                self.target = e
                return

    def strike(self):
        self.swings += 1
        double = self.st["every"] and self.swings % self.st["every"] == 0
        main = self.swing()
        if double and self.living():
            self.swing()
        if self.hero.bonus("cleave") and self.swings % 4 == 0:
            for e in self.living():
                if e is not main:
                    self.hurt(e, max(1, round(self.st["dmg"] * 0.6)), (255, 215, 130))

    def swing(self):
        alive = self.living()
        e = self.target if self.target in alive else random.choice(alive)
        crit = random.random() * 100 < self.st["crit"]
        dmg = self.st["dmg"] * (self.st["critx"] if crit else 1) * random.uniform(0.9, 1.1)
        if self.hero.bonus("execute") and e.hp < e.max * 0.3:
            dmg *= 1.6
        dmg = max(1, round(dmg))
        self.lunge = 0.2
        if crit:
            self.shake = 0.2
        leech = self.hero.bonus("leech")
        if leech:
            self.hp = min(self.st["life"], self.hp + max(1, round(min(dmg, e.hp) * leech)))
        self.hurt(e, dmg, (255, 210, 60) if crit else (245, 245, 245), crit)
        return e

    def hurt(self, e, dmg, color, big=False):
        if e.hp <= 0:
            return
        e.hp -= dmg
        e.flash, e.recoil = 0.1, 0.18
        self.number(e.x, e.rect().top, f"{dmg}{'!' if big else ''}", color, 28 if big else 20)
        if e.hp <= 0:
            self.kill(e)
        elif "boss" in e.d:
            self.boss_phase(e)

    def boss_phase(self, e):
        """Phase 2 below 66%: summons help. Phase 3 below 33%: enraged."""
        frac = e.hp / e.max
        if e.phase == 1 and frac < 0.66:
            e.phase = 2
            used = {a.spot for a in self.living()}
            free = [i for i in range(3) if i not in used]
            self.enemies = [a for a in self.enemies if a.spot not in free]
            self.enemies += [Enemy(k, i, self.scaling * 0.7) for i, k in zip(free, e.d["boss"])]
            self.number(e.x, e.rect().top - 10, "TO ME!", (255, 170, 60), 24)
        elif e.phase == 2 and frac < 0.33:
            e.phase = 3
            e.delay *= 0.75
            self.shake = 0.4
            self.number(e.x, e.rect().top - 10, "ENRAGED!", (255, 80, 60), 26)

    def kill(self, e):
        e.fade = 0.4
        if self.hero.bonus("frenzy"):
            self.frenzy = 4.0
        xp = round(e.d["xp"] * self.scaling ** 0.6)
        self.xp += xp
        self.ups += self.hero.gain_xp(xp)
        for _ in range(18):
            self.parts.append([e.x, e.y - 18, random.uniform(-70, 70), random.uniform(-110, 10),
                               random.uniform(0.3, 0.8), random.choice([(255, 230, 120), (255, 255, 255), (230, 90, 90)])])
        if random.random() < 0.28:
            self.drop(e.x, e.y - 40)

    def drop(self, x, y):
        item = make_item(self.ilvl)
        self.loot.append(item)
        self.hero.give(item)
        self.number(x, y, "LOOT!", RARITIES[item["rarity"]][1], 22)

    def enemy_attack(self, e):
        hurt = [a for a in self.living() if a.hp < a.max]
        if e.d.get("ai") == "healer" and hurt:
            a = min(hurt, key=lambda a: a.hp / a.max)
            amount = min(a.max - a.hp, round(9 * self.scaling))
            a.hp += amount
            self.number(a.x, a.rect().top, f"+{amount}", (110, 240, 130))
            return
        # heavy hitters and casters use special attacks: they ignore armor, the shield stops them
        special = e.d.get("ai") in ("heavy", "healer")
        dmg = max(1, round(e.dmg * (1 if special else 1 - self.st["reduce"])))
        e.lunge, self.flash = 0.2, 0.08
        if e.d.get("ai") == "heavy":
            self.shake = 0.35
        if special and self.shield > 0:
            blocked = min(self.shield, dmg)
            self.shield -= blocked
            dmg -= blocked
            self.number(150, 70, f"blocked {round(blocked)}", (130, 210, 255), 18)
            if self.hero.bonus("feedback"):
                self.hurt(e, max(1, round(blocked * 2)), (130, 230, 255))
        if dmg >= 1:
            dmg = round(dmg)
            self.hp -= dmg
            self.number(130, 95, f"-{dmg}", (215, 120, 255) if special else (255, 100, 90), 20)
            if self.hero.bonus("thorns"):
                self.hurt(e, max(1, round(dmg * self.hero.bonus("thorns"))), (170, 230, 120))
        if self.hero.bonus("wind") and not self.winded and 0 < self.hp < self.st["life"] * 0.3:
            self.winded = True
            self.hp = min(self.st["life"], self.hp + round(self.st["life"] * 0.4))
            self.number(130, 60, "SECOND WIND!", (140, 255, 160), 24)

    def finish(self, result):
        self.over = result
        if result != "VICTORY":
            return
        if self.node in SHARD_NODES and SHARD_NODES[self.node] not in self.hero.shards:
            self.new_shard = SHARD_NODES[self.node]
            self.hero.shards.add(self.new_shard)
        if self.node not in self.hero.cleared:
            self.first_clear = True
            self.hero.skill_points += 1
        self.hero.cleared.add(self.node)
        self.drop(320, 60)

    def update(self, dt):
        self.t += dt
        for name in ("lunge", "flash", "shake"):
            setattr(self, name, max(0, getattr(self, name) - dt))
        for e in self.enemies:
            for name in ("flash", "recoil", "lunge", "fade"):
                setattr(e, name, max(0, getattr(e, name) - dt))
        for f in self.floats:
            f[1] -= 25 * dt
            f[5] -= dt
        for p in self.parts:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += 220 * dt
            p[4] -= dt
        self.floats = [f for f in self.floats if f[5] > 0]
        self.parts = [p for p in self.parts if p[4] > 0]
        if self.over or self.t < 0.8:  # intro
            return
        if self.hp <= 0:
            self.finish("DEFEAT")
            return
        if not self.living():
            self.end_t += dt
            if self.end_t > 0.8:
                self.end_t = 0
                if self.wave + 1 < len(self.waves):
                    self.next_wave()
                else:
                    self.finish("VICTORY")
            return
        self.frenzy = max(0, self.frenzy - dt)
        self.shield = min(self.st["shield"], self.shield + self.st["shield"] * self.hero.bonus("recharge") * dt)
        self.timer += dt * (1.4 if self.frenzy else 1)
        if self.timer >= 1 / self.st["aspd"]:
            self.timer = 0
            self.strike()
        for e in self.living():
            e.timer += dt
            if e.timer >= e.delay and self.hp > 0 and e.hp > 0:
                e.timer = 0
                self.enemy_attack(e)

    def draw(self, ui, mouse):
        """Draws onto ui.s, which is the 640x200 view while this runs."""
        s = ui.s
        s.blit(backdrop(self.region), (0, 0))
        slide = max(0, 1 - self.t / 0.7) ** 2
        tip = None
        for e in sorted(self.enemies, key=lambda e: e.y):
            if e.hp <= 0 and e.fade <= 0:
                continue
            x = e.x + slide * 260 + math.sin(e.recoil * 60) * e.recoil * 30 - math.sin(e.lunge * 15.7) * 40
            y = e.y + math.sin(e.lunge * 15.7) * 12
            img = enemy_sprite(e.kind, e.scale, e.flash > 0)
            w = img.get_width()
            pygame.draw.ellipse(s, shade(REGIONS[self.region][4], -25), (x - w * 0.45, y - 5, w * 0.9, 10))
            if e.hp <= 0 and int(e.fade * 20) % 2:
                continue
            s.blit(img, img.get_rect(midbottom=(x, y + int(math.sin(self.t * 4 + e.x) * 1.5))))
            top = max(14, y - img.get_height() - 6)
            if e.hp > 0:
                bw = 80 if "boss" in e.d else 44
                ui.bar((x - bw // 2, top, bw, 4), e.hp / e.max, (225, 75, 75))
                if e.d.get("ai") == "heavy" and e.timer > e.delay - 1.2:
                    ui.bar((x - bw // 2, top + 6, bw, 2), (e.timer - e.delay + 1.2) / 1.2, (255, 160, 40))
                    ui.text("SMASH!", (x, top - 8), (255, 150, 50), 18, "center")
                if e.d.get("ai") == "healer":
                    ui.text("+", (x + bw // 2 + 6, top + 2), (110, 240, 130), 22, "center")
                if e is self.target:
                    ax, ay = x - bw // 2 - 9, top + 2 + math.sin(self.t * 8) * 2
                    pygame.draw.polygon(s, (255, 230, 80), [(ax - 5, ay - 6), (ax + 5, ay), (ax - 5, ay + 6)])
                if e.rect().collidepoint(mouse):
                    tip = [e.d["name"], f"HP {e.hp}/{e.max}", "Click to target"]
        hx = 130 - slide * 220 + math.sin(self.lunge * 15.7) * 55
        hy = 192 - math.sin(self.lunge * 15.7) * 16
        pygame.draw.ellipse(s, shade(REGIONS[self.region][3], -50), (hx - 42, hy - 9, 84, 15))
        img = hero_sprite(self.hero.look, self.hero.gear, 5, self.flash > 0)
        s.blit(img, img.get_rect(midbottom=(hx, hy + int(math.sin(self.t * 3) * 1.5))))
        if self.shield >= 1:                  # energy bubble
            r = pygame.Rect(0, 0, 118, 150 + int(math.sin(self.t * 5) * 3))
            r.midbottom = (hx, hy + 6)
            pygame.draw.ellipse(s, (110, 200, 255), r, 2)
            pygame.draw.arc(s, (230, 250, 255), r.inflate(-8, -8), 1.7, 2.8, 2)
        for p in self.parts:
            pygame.draw.rect(s, p[5], (int(p[0]), int(p[1]), 3, 3))
        for f in self.floats:
            ui.text(f[2], (f[0], f[1]), f[3], f[4], "center")
        ui.text(f"{self.name}   Wave {self.wave + 1}/{len(self.waves)}", (8, 6), size=18)
        ui.text(f"HP {max(0, self.hp)}/{self.st['life']}", (8, 22))
        ui.bar((8, 36, 170, 7), self.hp / self.st["life"], (90, 210, 100))
        if self.st["shield"]:
            ui.text(f"Shield {round(self.shield)}", (8, 47), (130, 210, 255))
            ui.bar((8, 61, 170, 4), self.shield / self.st["shield"], (110, 200, 255))
        if self.t < 0.45:  # screen wipe
            k = 1 - self.t / 0.45
            for i in range(10):
                pygame.draw.rect(s, (14, 10, 24), (0 if i % 2 else W - W * k, i * 20, W * k + 1, 20))
        return tip


# ===================== GAME =====================
TABS = [("map", "Map [M]", pygame.K_m), ("attr", "Stats [A]", pygame.K_a),
        ("skill", "Skills [K]", pygame.K_k), ("forge", "Forge [F]", pygame.K_f)]


class Game:
    def __init__(self, screen):
        self.ui = UI(screen)
        self.hero = Hero()
        self.state, self.tab, self.battle = "title", "map", None
        self.sel = None            # pinned item
        self.hovered = None        # item under the mouse this frame
        self.node = None           # selected map node
        self.cam, self.cam_to, self.drag = 0.0, 0.0, None
        self.popup, self.popup_t = "", 0
        self.confirm = None
        self.celebrate, self.celebrate_t = None, 0.0
        self.reveal, self.reveal_t = None, 0.0     # region waiting to be uncovered
        self.t, self.fade = 0.0, 1.0

    def say(self, msg, secs=2.0):
        self.popup, self.popup_t = msg, secs

    def go(self, state):
        self.state, self.sel, self.fade = state, None, 1.0

    def open_tab(self, tab):
        self.tab, self.node = tab, None
        if tab == "map" and self.battle and self.battle.over:
            self.battle = None

    def start_battle(self, node):
        self.battle = Battle(self.hero, node)
        self.tab, self.node, self.fade = "map", None, 0.6

    # ---------- item actions ----------
    def gear_changed(self):
        if self.battle and not self.battle.over:
            self.battle.refresh()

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
        if item["rarity"] >= 3 and self.confirm is not item:
            self.confirm = item
            self.say(f"Scrap this {RARITIES[item['rarity']][0]} item? Press scrap again.")
            return
        value = scrap_value(item)
        earned = self.hero.scrap(item)
        self.sel = self.confirm = None
        if earned:
            self.say("FORGE REWARD:  " + ", ".join(earned), 3.0)
        else:
            self.say(f"+{value} scrap", 0.8)

    # ---------- screens ----------
    def title(self):
        ui, s = self.ui, self.ui.s
        s.fill((20, 14, 36))
        for i in range(90):
            if math.sin(self.t * 2 + i) > -0.5:
                s.set_at(((i * 97) % W, (i * 53) % 260), (190, 180, 230))
        cy = 54 + math.sin(self.t * 2) * 3
        pts = [(288, cy + 24), (284, cy - 8), (302, cy + 6), (320, cy - 18), (338, cy + 6), (356, cy - 8), (352, cy + 24)]
        pygame.draw.polygon(s, (230, 175, 50), pts)
        pygame.draw.polygon(s, (255, 230, 130), pts, 2)
        for i, x in enumerate((302, 320, 338)):
            draw_shard(s, x, cy + 14, i, True, 6)
        for word, y, px in (("THE TRIUNE", 105, 8), ("CROWN", 170, 11)):
            x = (W - (len(word) * 6 - 1) * px) // 2
            for ch in word:
                for row, bits in enumerate(GLYPHS.get(ch, "").split()):
                    for c, b in enumerate(bits):
                        if b == "1":
                            r = pygame.Rect(x + c * px, y + row * px, px - 1, px - 1)
                            pygame.draw.rect(s, (80, 40, 40), r.move(2, 3))
                            pygame.draw.rect(s, (255, 235 - row * 17, 140 - row * 14), r)
                x += 6 * px
        if ui.button((260, 280, 120, 26), "Begin Quest"):
            self.go("create")

    def create(self, keys):
        ui, h = self.ui, self.hero
        ui.s.fill((26, 20, 40))
        ui.text("WHO SEEKS THE CROWN?", (320, 24), (255, 220, 120), 30, "center")
        ui.panel((60, 50, 220, 250))
        bare = {s: None for s in SLOTS}
        show = bare
        if (self.t % 6) > 3:      # preview how the favourite colour looks on gear
            show = {s: {"slot": s, "kind": k, "ilvl": 4, "rarity": 1}
                    for s, k in zip(SLOTS, ("Sword", "Kite Shield", "Mail", "Band"))}
        img = hero_sprite(h.look, show, 7)
        ui.s.blit(img, img.get_rect(center=(170, 165)))
        ui.text("with gear" if show is not bare else "starting out", (170, 284), (160, 150, 185), anchor="center")
        for i, (name, opts) in enumerate(LOOK_OPTIONS.items()):
            y = 54 + i * 40
            ui.panel((310, y, 270, 32))
            ui.text("Favorite Color" if name == "Favorite" else name, (322, y + 11), (255, 220, 120))
            label, col = opts[h.look[name]]
            ui.text(label, (500, y + 16), anchor="center")
            if col:
                pygame.draw.rect(ui.s, col, (420, y + 9, 24, 14))
            for x, step, arrow in ((452, -1, "<"), (546, 1, ">")):
                if ui.button((x, y + 6, 24, 20), arrow):
                    h.look[name] = (h.look[name] + step) % len(opts)
        if ui.button((120, 316, 110, 26), "Randomize [R]") or pygame.K_r in keys:
            h.look = {k: random.randrange(len(v)) for k, v in LOOK_OPTIONS.items()}
        if ui.button((390, 316, 130, 26), "Begin [Enter]") or pygame.K_RETURN in keys:
            self.go("play")
            self.say(INTRO[-1] + " Train in the yard!", 4.0)

    def top_bar(self):
        ui, h = self.ui, self.hero
        pygame.draw.rect(ui.s, (18, 14, 30), (0, 0, W, 20))
        for i, (tab, label, _) in enumerate(TABS):
            if tab == "map" and self.battle:
                label = "Battle [M]"
            if tab == "attr" and h.points:
                label = f"Stats [A] +{h.points}"
            if tab == "skill" and h.skill_points:
                label = f"Skills [K] +{h.skill_points}"
            if ui.button((2 + i * 80, 1, 77, 17), label, active=self.tab == tab):
                self.open_tab(tab)
        ui.text(f"Lv {h.level}", (330, 5), (140, 200, 255))
        ui.bar((370, 7, 120, 6), h.xp / h.xp_need(), (90, 160, 255))
        if ui.over((330, 0, 165, 20)):
            ui.tip = [f"XP {h.xp}/{h.xp_need()}", f"Each level gives {POINTS_PER_LEVEL} attribute points."]
        ui.text(f"Crown {len(h.shards)}/3", (570, 5), (255, 220, 120), anchor="topright")
        for i in range(3):
            draw_shard(ui.s, 586 + i * 18, 10, i, i in h.shards, 8)

    def map_view(self, keys, mouse):
        ui, h = self.ui, self.hero
        s = ui.s
        inside = s.get_rect().collidepoint(mouse)
        held = pygame.key.get_pressed()
        self.cam_to += (held[pygame.K_RIGHT] - held[pygame.K_LEFT]) * 7
        for i, k in enumerate((pygame.K_1, pygame.K_2, pygame.K_3)):
            if k in keys:
                if i < h.visible_regions():
                    self.cam_to = (0, 440, 880)[i]
        if ui.down and self.drag is not None:
            self.cam_to -= mouse[0] - self.drag
            self.cam = self.cam_to
            self.drag = mouse[0]
        else:
            self.drag = mouse[0] if ui.down and inside and not self.node_panel_rect(mouse) else None
        if self.reveal is not None and self.reveal_t == 0:
            self.cam_to, self.reveal_t = REGION_X[self.reveal] - (60 if self.reveal < 3 else 0), 2.0
        edge = MAP_W if h.visible_regions() == 4 else REGION_X[3]
        self.cam_to = max(0, min(edge - W, self.cam_to))
        self.cam += (self.cam_to - self.cam) * 0.2
        cam = int(self.cam)
        visible = h.visible_regions()
        s.blit(world_map(min(3, visible)), (-cam, 0))
        for n, node in enumerate(NODES):
            if node[1] >= visible:
                continue
            parent = node[5] if node[5] is not None else (0 if n == 1 else None)
            if parent is None:
                continue
            a, b = pygame.Vector2(NODES[parent][2]), pygame.Vector2(node[2])
            open_ = h.unlocked(n)
            for j in range(int(a.distance_to(b) // 8) + 1):
                p = a.lerp(b, j * 8 / max(8, a.distance_to(b))) if a != b else a
                pygame.draw.circle(s, (250, 225, 150) if open_ else (60, 50, 60), (p.x - cam, p.y), 2)
        block = self.node_panel_rect(mouse)
        for n, (name, reg, (x, y), *_) in enumerate(NODES):
            x -= cam
            if not -40 < x < W + 40 or reg >= visible:
                continue
            open_, done = h.unlocked(n), n in h.cleared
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
            pygame.draw.circle(s, (20, 16, 28), (x, y + 2), rad + 1)
            col = (80, 180, 90) if done else ((200, 60, 60) if boss else (240, 180, 60)) if open_ else (95, 90, 105)
            pygame.draw.circle(s, col, (x, y), rad)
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
                tag = "SHARD CLAIMED" if shard in h.shards else "CROWN SHARD"
                ui.panel((x - 45, y + 38, 90, 14), (50, 30, 50), SHARD_COLORS[shard])
                ui.text(tag, (x, y + 45), (255, 230, 140), 15, "center")
            ui.text(name, (x, y + rad + (16 if boss else 9)), (255, 255, 255) if open_ else (190, 185, 200), 15, "center")
            if (mouse[0] - x) ** 2 + (mouse[1] - y) ** 2 < (rad + 4) ** 2 and not block:
                ui.tip = [name, f"Recommended power {self.node_power(n)}", "Click to select" if open_ else "Locked"]
                if ui.click and open_:
                    ui.click = False
                    self.node = n
        for reg, x in enumerate((8, 505, 945, 1395)):
            if reg < visible:
                ui.text(REGIONS[reg][0].upper(), (x - cam, 6), (255, 230, 160), 20)
            elif reg < 3:
                cx = REGION_X[reg] + (150 if reg == 1 else 210) - cam
                ui.text("UNEXPLORED", (cx, 124), (215, 215, 225), 22, "center")
                ui.text("Claim the previous crown shard", (cx, 140), (180, 180, 195), 15, "center")
        if self.reveal is not None and self.reveal_t > 0:     # fog lifting off a new region
            self.reveal_t -= self.dt
            fog = _cache.get("fog") or _cache.setdefault("fog", pygame.Surface((W, VIEW.h)))
            fog.fill((120, 120, 135))
            fog.set_alpha(int(220 * max(0, self.reveal_t - 0.6) / 1.4))
            s.blit(fog, (0, 0))
            ui.text(f"{REGIONS[self.reveal][0].upper()} REVEALED", (320, 60), (255, 235, 140), 36, "center")
            if self.reveal_t <= 0:
                self.reveal, self.reveal_t = None, 0.0
        ui.text("Drag or arrow keys to look around  |  1 2 3 jump to region", (W // 2, 190), (230, 225, 240), 15, "center")
        for x, d, arrow in ((4, -220, "<"), (616, 220, ">")):
            if ui.button((x, 90, 20, 26), arrow):
                self.cam_to += d
        if self.node is not None:
            n = self.node
            name, reg, _, _, ilvl, _, waves = NODES[n]
            r = pygame.Rect(self.panel_x(), 24, 214, 150)
            ui.panel(r)
            ui.text(name, (r.x + 10, r.y + 10), (255, 220, 120), 20)
            mine, rec = self.power(), self.node_power(n)
            ui.text(f"Power {rec}   (yours {mine})", (r.x + 10, r.y + 28), (110, 230, 110) if mine >= rec else (240, 110, 100))
            foes = sorted({ENEMIES[k]["name"] for wave in waves for k in wave})
            for i, f in enumerate(foes[:4]):
                ui.text("- " + f, (r.x + 10, r.y + 44 + i * 11))
            ui.text(f"{len(waves)} waves, level {ilvl} loot", (r.x + 10, r.y + 91), (180, 170, 200))
            best = len(drop_weights(ilvl)) - 1
            ui.text(f"Best drop: {RARITIES[best][0]}", (r.x + 10, r.y + 115), RARITIES[best][1])
            if n in SHARD_NODES:
                ui.text("Guards a crown shard", (r.x + 10, r.y + 104), SHARD_COLORS[SHARD_NODES[n]])
            if ui.button((r.x + 10, r.bottom - 28, 130, 20), "Start [Space]") or pygame.K_SPACE in keys:
                self.start_battle(n)
            elif ui.button((r.x + 148, r.bottom - 28, 56, 20), "Close"):
                self.node = None

    def panel_x(self):
        return 400 if NODES[self.node][2][0] - self.cam < 330 else 26

    def node_panel_rect(self, mouse):
        return self.node is not None and pygame.Rect(self.panel_x(), 24, 214, 150).collidepoint(mouse)

    def power(self):
        st = self.hero.stats()
        return round(math.sqrt(st["dps"] * st["ehp"]))

    def node_power(self, n):
        return round(45 * NODES[n][3] * (1.8 if n == FINAL_NODE else 1.15 if n in SHARD_NODES else 1))

    def battle_view(self, keys, mouse):
        ui, b = self.ui, self.battle
        shake = b.shake > 0
        tip = b.draw(ui, mouse)
        if shake:
            ui.s.scroll(random.randint(-3, 3), random.randint(-3, 3))
        if tip:
            ui.tip = tip
        if not b.over:
            if ui.button((540, 176, 92, 19), "Retreat [Esc]") or pygame.K_ESCAPE in keys:
                self.battle = None
            elif ui.click and ui.s.get_rect().collidepoint(mouse):
                b.click(mouse)
            return
        ui.panel((170, 34, 300, 132))
        won = b.over == "VICTORY"
        ui.text(b.over, (320, 54), (255, 220, 90) if won else (240, 100, 100), 34, "center")
        ui.text(f"XP +{b.xp}    Drops: {len(b.loot)} (in your loot)", (320, 78), anchor="center")
        msg = (f"LEVEL UP!  +{b.ups * POINTS_PER_LEVEL} attribute points" if b.ups
               else "" if won else "Train, upgrade gear, and try again.")
        ui.text(msg, (320, 94), (140, 220, 255), anchor="center")
        if b.first_clear:
            ui.text("First clear!  +1 SKILL POINT", (320, 110), (210, 160, 255), anchor="center")
        elif won and b.node == 0:
            ui.text("Mossy Gate awaits when you're stronger.", (320, 110), (200, 190, 215), anchor="center")
        if ui.button((190, 132, 125, 22), "Fight again [Space]") or pygame.K_SPACE in keys:
            self.start_battle(b.node)
        elif ui.button((325, 132, 125, 22), "Map [Esc]") or pygame.K_ESCAPE in keys:
            self.battle = None

    def attr_view(self, keys):
        ui, h = self.ui, self.hero
        ui.s.fill((26, 20, 40))
        st = h.stats()
        ui.panel((8, 8, 330, 184))
        ui.text(f"ATTRIBUTES     Points: {h.points}", (20, 18), (255, 220, 120), 20)
        values = {"life": f"{st['life']}", "dmg": f"{st['dmg']}", "armor": f"{st['armor']}", "aspd": f"{st['aspd']:.2f}/s"}
        plain = {"life": f"Max Life {st['life']}: damage you can take before falling.",
                 "dmg": f"Damage {st['dmg']}: dealt by each hit.",
                 "armor": f"Armor {st['armor']}: reduces damage taken by {st['reduce']:.0%}.",
                 "aspd": f"You attack every {1 / st['aspd']:.2f} seconds."}
        for i, key in enumerate(ATTRS):
            y = 42 + i * 34
            ui.text(f"[{i + 1}]  {ATTRS[key][0].replace(' %', '')}", (20, y + 6), size=18)
            ui.text(values[key], (260, y + 6), size=18, anchor="topright")
            if ui.over((16, y, 250, 22)):
                ui.tip = [plain[key]]
            r = pygame.Rect(290, y, 28, 22)
            if ui.over(r):
                n = h.stats(extra=key)
                ui.tip = [f"Next point: +{ATTRS[key][1]} {ATTRS[key][0]}",
                          f"Eff. DPS {st['dps']:.1f} -> {n['dps']:.1f}",
                          f"Eff. Health {st['ehp']:.0f} -> {n['ehp']:.0f}"]
            if (ui.button(r, "+", h.points > 0) or (pygame.K_1 + i) in keys) and h.points > 0:
                h.points -= 1
                h.spent[key] += 1
                self.gear_changed()
        ui.panel((348, 8, 284, 184))
        ui.text("SUMMARY", (360, 18), (255, 220, 120), 20)
        rows = [("Crit chance", f"{st['crit']}%", f"{st['crit']}% of hits deal x{st['critx']} damage."),
                ("Effective DPS", f"{st['dps']:.1f}", "Average damage per second, crits included."),
                ("Effective Health", f"{st['ehp']:.0f}", "Raw damage needed to kill you after armor."),
                ("Damage reduction", f"{st['reduce']:.0%}", f"armor / (armor + {ARMOR_K})"),
                ("Power", f"{self.power()}", "Overall strength; compare with map locations."),
                ("Shield", f"{st['shield']}", "Blocks special (purple) damage. Learn Energy Shield in Skills.")]
        for i, (label, val, tip) in enumerate(rows):
            y = 44 + i * 23
            ui.text(label, (362, y), size=18)
            ui.text(val, (618, y), size=18, anchor="topright")
            if ui.over((358, y - 3, 266, 20)):
                ui.tip = [tip]

    def forge_view(self):
        ui, h = self.ui, self.hero
        ui.s.fill((30, 20, 30))
        ui.panel((60, 12, 520, 176))
        ui.text("THE SCRAP FORGE", (320, 30), (255, 200, 110), 26, "center")
        ui.text("Scrap loot (hover it and press S) to fill the bar.", (320, 50), (190, 175, 195), anchor="center")
        ui.text("NEXT REWARD", (320, 72), (180, 170, 200), anchor="center")
        ui.text(h.reward[2], (320, 90), (255, 235, 140), 28, "center")
        ui.bar((100, 108, 440, 18), h.scrap_bar / h.forge_goal(), (235, 140, 50))
        for i in range(5):      # embers
            x = 100 + int((self.t * 40 + i * 97) % max(1, 440 * h.scrap_bar / h.forge_goal() + 1))
            pygame.draw.rect(ui.s, (255, 230, 140), (x, 112 + (i * 5) % 12, 2, 2))
        ui.text(f"{h.scrap_bar} / {h.forge_goal()} scrap", (320, 138), anchor="center")
        ui.text(f"Rewards forged: {h.fills}     Skill points: {h.skill_points}", (320, 158), (160, 200, 240), anchor="center")
        ui.text("Spend skill points in the Skills tab [K].", (320, 174), (140, 130, 160), 15, "center")

    def skill_view(self):
        """Full-height overlay: covers the gear and loot while open."""
        ui, h = self.ui, self.hero
        s = ui.s
        s.fill((20, 15, 34), (0, 20, W, H - 20))
        for i in range(70):
            s.set_at(((i * 131) % W, 22 + (i * 71) % 336), (90, 75, 130))
        ui.text(f"SKILL TREE     Points: {h.skill_points}", (10, 28), (255, 220, 120), 22)
        ui.text(f"Earn points: first clear of a location, every {SKILL_POINT_EVERY} levels, and the Forge.",
                (10, 345), (170, 160, 195), 15)
        for branch, pos in (("Guard", (60, 48)), ("Might", (580, 48)), ("Arcane", (60, 330)), ("Tempo", (580, 330))):
            ui.text(branch.upper(), pos, SKILL_COLORS[branch], 20, "center")
        for key, sk in SKILLS.items():
            for need in sk[5]:
                lit = need in h.skills and key in h.skills
                col = SKILL_COLORS[sk[2]] if lit else (150, 135, 175) if need in h.skills else (60, 52, 80)
                pygame.draw.line(s, col, SKILLS[need][4], sk[4], 3 if lit else 2)
        for key, (name, short, branch, cost, pos, needs, _, desc) in SKILLS.items():
            owned, ready = key in h.skills, h.skill_ready(key)
            afford = ready and h.skill_points >= cost
            col = SKILL_COLORS[branch]
            size = 34 if key == "shield" else 30
            r = pygame.Rect(0, 0, size, size)
            r.center = pos
            over = ui.over(r)
            if afford:
                g = int(4 + math.sin(self.t * 5) * 2)
                pygame.draw.rect(s, col, r.inflate(g * 2, g * 2), 1, border_radius=8)
            fill = shade(col, -110) if owned else (50, 42, 74) if ready else (28, 24, 40)
            ui.panel(r.inflate(2, 2) if over else r, fill, col if owned or ready else (85, 78, 105))
            ui.text(short, pos, (255, 255, 255) if owned else (225, 215, 240) if ready else (115, 108, 135), 16, "center")
            if not owned:
                pygame.draw.circle(s, (20, 16, 28), r.bottomright, 7)
                ui.text(str(cost), r.bottomright, (255, 225, 120) if afford else (140, 130, 150), 15, "center")
            if over:
                state = ("Learned" if owned else f"Cost {cost}  -  click to learn" if afford
                         else f"Cost {cost}  -  need more points" if ready
                         else "Locked: learn " + " or ".join(SKILLS[n][0] for n in needs))
                ui.tip = [name, desc, state]
                if ui.click and h.learn(key):
                    ui.click = False
                    self.say(f"Learned {name}!", 1.2)
                    self.gear_changed()

    # ---------- always-visible bottom half ----------
    def item_rects(self):
        h = self.hero
        out = [(pygame.Rect(150 + (i % 2) * 36, 244 + (i // 2) * 36, 30, 30), h.gear[s], s) for i, s in enumerate(SLOTS)]
        out += [(pygame.Rect(329 + (i % 10) * 31, 239 + (i // 10) * 29, 26, 26),
                 h.bag[i] if i < len(h.bag) else None, None) for i in range(BAG_SIZE)]
        return out

    def bottom(self):
        ui, h = self.ui, self.hero
        ui.panel((2, 222, 314, 134))
        ui.panel((321, 222, 317, 134))
        ui.text("GEAR", (10, 228), (255, 220, 120))
        label = f"LOOT {len(h.bag)}/{BAG_SIZE}" + (f"  (+{len(h.waiting)} waiting)" if h.waiting else "")
        ui.text(label, (330, 227), (255, 220, 120), 15)
        ui.text("[E] equip  [S] scrap", (630, 227), (170, 160, 190), 15, "topright")
        img = hero_sprite(h.look, h.gear, 4)
        ui.s.blit(img, (22, 238))
        st = h.stats()
        for i, (txt, tip) in enumerate((
                (f"Life {st['life']}", "Max Life"), (f"Damage {st['dmg']}", "Damage per hit"),
                (f"Armor {st['armor']}", f"Reduces damage taken by {st['reduce']:.0%}"),
                (f"Speed {st['aspd']:.2f}/s", "Attacks per second"), (f"Crit {st['crit']}%", f"Crits deal x{st['critx']}"),
                (f"Power {self.power()}", "Compare with map locations"))):
            ui.text(txt, (232, 242 + i * 17))
            if ui.over((230, 240 + i * 17, 82, 15)):
                ui.tip = [tip]
        for rect, item, slot in self.item_rects():
            if ui.slot(rect, item, h.fav, self.t, item is not None and item is self.sel,
                       slot[:3].title() if slot else ""):
                if item:
                    self.hovered = item
                    if ui.click:
                        self.sel, ui.click = item, False
                elif slot:
                    ui.tip = [f"Empty {slot} slot"]

    def item_card(self, item, rect, pinned):
        ui, h = self.ui, self.hero
        worn = h.gear[item["slot"]] is item
        old = None if worn else h.gear[item["slot"]]
        r, mx = rect, rect.x + 10
        ui.panel(r, (22, 18, 34), RARITIES[item["rarity"]][1])
        ui.text(item["name"], (mx, r.y + 8), RARITIES[item["rarity"]][1], 18)
        sub = "Equipped" if worn else f"vs {old['name']}" if old else f"vs empty {item['slot']} slot"
        ui.text(sub, (mx, r.y + 22), (160, 150, 180), 15)
        y = r.y + 37
        keys = [k for k in STAT_NAMES if k in item["stats"] or (old and k in old["stats"])]

        def delta(d, yy, fmt="{:+d}"):
            col = (110, 230, 110) if d > 0.01 else (240, 100, 100) if d < -0.01 else (160, 160, 160)
            ui.text(fmt.format(d), (r.right - 10, yy), col, anchor="topright")
        for k in keys:
            new = item["stats"].get(k, 0)
            ui.text(f"{STAT_NAMES[k]}: {new}", (mx, y))
            if not worn:
                delta(new - (old["stats"].get(k, 0) if old else 0), y)
            y += 11
        if not worn:
            dd, de, verdict, col = h.compare(item)
            y += 4
            for label, d in (("Eff. DPS", dd), ("Eff. Health", de)):
                ui.text(label, (mx, y))
                delta(d, y, "{:+.1f}")
                y += 11
            ui.text(verdict, (r.centerx, y + 10), col, 24, "center")
        ui.text(f"Scrap value: {scrap_value(item)}", (r.centerx, r.bottom - 34 if pinned else r.bottom - 12), (200, 175, 130), 15, "center")
        if pinned:
            by = r.bottom - 26
            if worn:
                if ui.button((mx, by, 105, 20), "Unequip [U]"):
                    self.do_unequip(item)
            elif ui.button((mx, by, 70, 20), "Equip [E]"):
                self.do_equip(item)
            elif ui.button((mx + 76, by, 70, 20), "Scrap [S]"):
                self.do_scrap(item)
            if ui.button((r.right - 30, by, 20, 20), "x"):
                self.sel = None

    def card_rect(self, item, pinned):
        """Floats over the top view, next to the item's slot and never covering it."""
        slot = next((r for r, i, _ in self.item_rects() if i is item), None)
        if slot is None:
            return None
        n = len(set(item["stats"]) | set((self.hero.gear[item["slot"]] or {"stats": {}})["stats"]))
        h = 108 + n * 11 + (22 if pinned else 0)
        return pygame.Rect(max(4, min(W - 204, slot.centerx - 100)), 216 - h, 200, h)

    def play(self, keys):
        ui, h = self.ui, self.hero
        full = ui.s
        if self.sel and self.card_rect(self.sel, True) is None:
            self.sel = None
        if self.battle:
            before = self.battle.over
            self.battle.update(self.dt)
            if not before and self.battle.over and self.battle.new_shard is not None:
                self.celebrate, self.celebrate_t = self.battle.new_shard, 4.0
        if pygame.K_ESCAPE in keys and self.sel:     # Esc closes the item card first
            self.sel = None
            keys = keys - {pygame.K_ESCAPE}
        for tab, _, key in TABS:
            if key in keys:
                self.open_tab(tab)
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
            self.forge_view()
        elif self.battle:
            self.battle_view(keys, mouse)
        else:
            self.map_view(keys, mouse)
        ui.s, ui.mouse, ui.block = full, screen_mouse, screen_block
        self.bottom()
        # keybinds act on the hovered item, else the pinned one
        item = self.hovered or self.sel
        if item:
            if pygame.K_e in keys:
                self.do_equip(item)
            elif pygame.K_s in keys:
                self.do_scrap(item)
            elif pygame.K_u in keys:
                self.do_unequip(item)
        ui.block = None
        if self.sel and self.card_rect(self.sel, True):
            self.item_card(self.sel, self.card_rect(self.sel, True), True)
        hov = self.hovered
        if hov and hov is not self.sel and self.card_rect(hov, False):
            self.item_card(hov, self.card_rect(hov, False), False)
        if self.celebrate is not None:
            self.celebration()

    def celebration(self):
        ui, i = self.ui, self.celebrate
        self.celebrate_t -= self.dt
        age = 4.0 - self.celebrate_t
        ui.panel((120, 40, 400, 165), (28, 18, 48))
        k = max(0, min(1, (age - 2.4) / 1.0))     # the shard flies to the tracker
        x, y = 320 + (586 + i * 18 - 320) * k, 105 + (10 - 105) * k
        for j in range(12):
            a = self.t * 1.5 + j * math.pi / 6
            pygame.draw.line(ui.s, SHARD_COLORS[i], (x + math.cos(a) * 24, y + math.sin(a) * 24),
                             (x + math.cos(a) * (36 + j % 3 * 8), y + math.sin(a) * (36 + j % 3 * 8)))
        draw_shard(ui.s, x, y, i, True, 30 - 22 * k)
        ui.text(f"CROWN SHARD CLAIMED  {len(self.hero.shards)}/3", (320, 160), (255, 225, 120), 28, "center")
        nxt = min(3, i + 1)
        ui.text(REGIONS[nxt if len(self.hero.shards) < 3 else 3][5], (320, 184), anchor="center")
        if self.celebrate_t <= 0:
            self.celebrate = None
            self.reveal, self.reveal_t = i + 1, 0.0
            self.open_tab("map")

    def ending(self):
        ui = self.ui
        ui.s.fill((18, 8, 38))
        for i in range(120):
            ui.s.set_at(((i * 97) % W, int(i * 53 - self.t * (10 + i % 30)) % H), (220, 200, 255))
        for i in range(3):
            draw_shard(ui.s, 296 + i * 24, 60 + math.sin(self.t * 2 + i) * 4, i, True, 18)
        for i, line in enumerate(ENDING):
            ui.text(line, (320, 110 + i * 22), (255, 235, 180), 24, "center")
        img = hero_sprite(self.hero.look, self.hero.gear, 3)
        ui.s.blit(img, img.get_rect(center=(320, 270)))
        if ui.button((250, 320, 140, 24), "Keep playing"):
            self.battle = None
            self.go("play")

    def frame(self, dt, keys):
        ui = self.ui
        self.t += dt
        self.dt = dt
        ui.tip, ui.block = None, None
        if self.state == "play":
            self.play(keys)
            b = self.battle
            if b and b.node == FINAL_NODE and b.over == "VICTORY":
                self.battle = None
                self.go("ending")
        elif self.state == "create":
            self.create(keys)
        else:
            getattr(self, self.state)()
        if self.popup_t > 0:
            self.popup_t -= dt
            w = ui.font(18).size(self.popup)[0] + 30
            ui.panel((320 - w // 2, 22, w, 22), (70, 48, 30))
            ui.text(self.popup, (320, 33), (255, 230, 140), 18, "center")
        ui.draw_tip()
        if self.fade > 0:
            veil = _cache.get("veil") or _cache.setdefault("veil", pygame.Surface((W, H)))
            veil.set_alpha(int(255 * self.fade))
            ui.s.blit(veil, (0, 0))
            self.fade -= dt * 4


async def main():
    pygame.init()
    pygame.display.set_mode((W * 2, H * 2), pygame.RESIZABLE)
    pygame.display.set_caption("The Triune Crown")
    screen = pygame.Surface((W, H))
    game = Game(screen)
    clock = pygame.time.Clock()
    running = True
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
        ui.click = False
        clicked = None
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                keys.add(ev.key)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                clicked = to_game(ev.pos)
        ui.mouse = clicked or to_game(pygame.mouse.get_pos())
        ui.click = clicked is not None
        ui.down = pygame.mouse.get_pressed()[0]
        game.frame(dt, keys)
        window.fill((0, 0, 0))
        window.blit(pygame.transform.scale(screen, size), off)
        pygame.display.flip()
        await asyncio.sleep(0)
    pygame.quit()


if __name__ == "__main__":
    asyncio.run(main())
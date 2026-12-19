"""Kategoria pesa-rezerva tuir PDF *Honda Parts Price List* (Buy/Sell no ho imajen): 7 kategoria."""
import re

# (naran, slug ikon, abreviasaun SKU, kór, margin alvu % husi PDF)
CATALOG = [
    ('Engine Components', 'engine-components', 'ENG', '#c62828', 30),
    ('Transmission', 'transmission', 'TRN', '#1565c0', 28),
    ('Electrical', 'electrical', 'ELC', '#ef6c00', 32),
    ('Frame & Suspension', 'frame-suspension', 'FRM', '#6a1b9a', 25),
    ('Body Parts', 'body-parts', 'BDY', '#2e7d32', 35),
    ('Brake System', 'brake-system', 'BRK', '#ad1457', 30),
    ('Maintenance Supplies', 'maintenance-supplies', 'MNT', '#00695c', 40),
]
NAMES = [c[0] for c in CATALOG]
BY_NAME = {c[0]: c for c in CATALOG}

# palavra-xave (naran pesa iha Indonézia/Inglés) -> kategoria. Orden importante: ne'ebé espesífiku mai uluk.
RULES = [
    ('Brake System', r'\b(REM|BRAKE|REMP|MASTER|CALIPER|DISC|ROTOR|CAKRAM)\b'),
    ('Transmission', r'\b(KAMPAS GANDA|GANDA|CVT|BELT|V-BELT|ROLLER|ROLLER|RANTAI|CHAIN|GEAR|GIR|KOPLING|CLUTCH|KIPROK|PULLY|PULLEY|DRIVE|PULI|PULSE|TIMING|CAM CHAIN|ROTAK|TENSIONER|TENISONER|RUMAH ROLLER|LAKER CVT)\b'),
    ('Electrical', r'\b(BOHLAM|LAMPU|LED|BUSI|SPARK|KOIL|COIL|CDI|REGULATOR|RECTIFIER|KUNCI KONTAK|SEKRING|SEKERING|AKI|BATTERY|SAKLAR|SWITCH|SENSOR|KABEL BINTIK|SEIN|LAMPU|STOPLAMP|SPEEDOMETER|KLAKSON|FLASHER|IGNITION|STARTER|DINAMO|SEN|JELLY|RELLAY|RELAY|KILOMETER)\b'),
    ('Frame & Suspension', r'\b(SHOCK|SOK|FORK|SWING|COMSTIR|STEERING|BUSHING|STAND|SPAKBOR|HUB|BRACKET|FOOTSTEP|STEP)\b'),
    ('Body Parts', r'\b(COVER|FENDER|SPION|MIRROR|JOK|SEAT|SADDLE|BODY|STICKER|STRIPING|COWL|HANDGRIP|GRIP|KNALPOT|MUFFLER|TUTUP|LIS|BEMPER|BUMPER|KARPET|KESET|HUNGGER|HANGER|CORONGAN)\b'),
    ('Engine Components', r'\b(PISTON|SILINDER|CYLINDER|BLOCK|KLEP|VALVE|PAKING|GASKET|BEARING|LAHER|NOKEN|SEAL|BORING|CRANK|KARBURATOR|CARBURETOR|INJEKTOR|INJECTOR|LIFTER|ROCKER|HEAD|KIT PROT|PROT|KABEL GAS|INJKETOR|INJEKSI|TOP SET|PAMPERS)\b'),
    ('Maintenance Supplies', r'\b(OLI|OIL|FILTER|GREASE|GEMUK|CLEANER|LEM|ALAT|TOOL|WRENCH|CHAIN LUBE|AIR FILTER|SARINGAN|COOLANT|AIR RADIATOR)\b'),
]
_COMPILED = [(name, re.compile(rx)) for name, rx in RULES]


def guess_category(part_name):
    """Naran kategoria (husi 7 iha PDF) ba naran pesa; None se la hetan."""
    up = (part_name or '').upper()
    for name, rx in _COMPILED:
        if rx.search(up):
            return name
    return None

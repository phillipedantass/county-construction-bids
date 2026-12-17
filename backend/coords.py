# City-center coordinates (pin at city level, not project address). Editable.
MINNEAPOLIS=(44.9778,-93.2650)
CITY_COORDS={
'Minneapolis':(44.9778,-93.2650),'St. Paul':(44.9537,-93.0900),'Bloomington':(44.8408,-93.2983),'Plymouth':(45.0105,-93.4555),
'Maple Grove':(45.0725,-93.4558),'Woodbury':(44.9239,-92.9594),'Burnsville':(44.7677,-93.2777),'Shakopee':(44.7974,-93.5269),
'Champlin':(45.1736,-93.3944),'St. Louis Park':(44.9483,-93.3480),'Hopkins':(44.9253,-93.4113),'Eagan':(44.8041,-93.1669),
'Edina':(44.8897,-93.3500),'Eden Prairie':(44.8547,-93.4708),'Minnetonka':(44.9212,-93.4687),'Brooklyn Park':(45.0941,-93.3563),
'Brooklyn Center':(45.0761,-93.3327),'Blaine':(45.1608,-93.2350),'Coon Rapids':(45.1200,-93.2872),'Lakeville':(44.6497,-93.2427),
'Apple Valley':(44.7319,-93.2177),'Rosemount':(44.7394,-93.1258),'Inver Grove Heights':(44.8480,-93.0433),'Cottage Grove':(44.8275,-92.9438),
'Oakdale':(44.9819,-92.9649),'Roseville':(45.0061,-93.1566),'Richfield':(44.8833,-93.2833),'Fridley':(45.0861,-93.2633),
'Prior Lake':(44.7133,-93.4227),'Savage':(44.7794,-93.3361),'Little Canada':(45.0319,-93.0822),'Arden Hills':(45.0622,-93.1566),
'Andover':(45.2339,-93.2975),'Anoka':(45.1977,-93.3861),'Anoka County':(45.2700,-93.2500),'Carver':(44.7622,-93.6244),
'Chaska':(44.7894,-93.6022),'Chisago City':(45.3680,-92.8855),'Cokato':(45.0769,-94.1897),'Columbus':(45.2708,-93.0611),
'Elk River':(45.3039,-93.5677),'Hampton':(44.6039,-93.0566),'Hutchinson':(44.8911,-94.3686),'Mahtomedi':(45.0619,-92.9536),
'Mankato':(44.1636,-93.9994),'Mendota Heights':(44.8850,-93.1669),'Menomonie WI':(44.8756,-91.9188),'North Oaks':(45.0908,-93.1130),
'Northfield':(44.4583,-93.1616),'Ramsey':(45.2639,-93.4569),'Robbinsdale':(45.0322,-93.3372),'Rochester':(44.0121,-92.4802),
'San Francisco Twp':(44.7350,-93.7500),'Shoreview':(45.0866,-93.1397),'South St. Paul':(44.8842,-93.0569),'St. Cloud':(45.5608,-94.1622),
'St. Francis':(45.3878,-93.3519),'Vadnais Heights-Woodbury':(45.0539,-93.0644),'Washington County parks':(45.0564,-92.8060),
'Wayzata':(44.9739,-93.5066),'White Bear Lake':(45.0844,-93.0099),'Afton':(44.9089,-92.7858),'Austin':(43.6666,-92.9746),
'Eau Claire WI':(44.8113,-91.4985),'MSP Airport':(44.8848,-93.2223),'Metro District':(44.9778,-93.2650)}

# --- persistent geocode cache (disk, atomic) + strict validation ---
import json as _json, os as _os, tempfile as _tempfile
from pathlib import Path as _Path
from parser import valid_coord as _valid_coord

CACHE_PATH = _Path(_os.environ.get(
    "COORDS_CACHE",
    _Path(__file__).resolve().parent.parent / "data" / "coords-cache.json"))
_mem_cache = None

def _load_cache():
    global _mem_cache
    if _mem_cache is None:
        try:
            raw = _json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            _mem_cache = {str(k): _valid_coord(v[0], v[1]) for k, v in raw.items()
                          if isinstance(v, (list, tuple)) and len(v) == 2}
            _mem_cache = {k: v for k, v in _mem_cache.items() if v}
        except Exception:
            _mem_cache = {}
    return _mem_cache

def _save_cache():
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = _tempfile.mkstemp(dir=str(CACHE_PATH.parent), suffix=".tmp")
    try:
        with _os.fdopen(fd, "w", encoding="utf-8") as fh:
            _json.dump({k: list(v) for k, v in _load_cache().items()}, fh, ensure_ascii=False, sort_keys=True)
            fh.flush(); _os.fsync(fh.fileno())
        _os.replace(tmp, CACHE_PATH)  # atomic: never a half-written cache
    finally:
        if _os.path.exists(tmp): _os.unlink(tmp)

def resolve(city, geocoder=None):
    """City -> validated (lat,lng) or None. Built-in table first, then disk
    cache, then optional geocoder(city)->(lat,lng) whose result is validated
    and persisted atomically. Invalid/(0,0) coords are rejected, not cached."""
    if not city: return None
    hit = CITY_COORDS.get(city)
    if hit: return _valid_coord(*hit)
    cache = _load_cache()
    if city in cache: return cache[city]
    if geocoder is None: return None
    coord = _valid_coord(*(geocoder(city) or (None, None)))
    if coord is None: return None
    cache[city] = coord; _save_cache()
    return coord

def remember(city, lat, lng):
    coord = _valid_coord(lat, lng)
    if not city or coord is None: return None
    _load_cache()[city] = coord; _save_cache()
    return coord

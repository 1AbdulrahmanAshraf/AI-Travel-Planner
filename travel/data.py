"""Structured synthetic dataset. All prices, capacity, hours and transport times are fixtures."""
import sqlite3
from pathlib import Path
from .schemas import Attraction, Hotel, Transport

# id, name, tags, zone, ticket per person, visit minutes, opening hours
FIXTURES = {
    "Cairo": [
        ("c1","Egyptian Museum","history,art","center",250,120,9,17),
        ("c2","Giza Pyramids","history,photography","giza",400,150,8,16),
        ("c3","Al-Azhar Park","nature,photography","old",100,90,9,20),
        ("c4","Khan el-Khalili","shopping,culture,food","old",0,90,10,20),
        ("c5","Cairo Tower","photography,city","center",200,60,9,20),
        ("c6","Coptic Cairo","history,culture","old",40,90,9,16),
        ("c7","Nile Corniche","nature,walking,photography","center",0,60,8,20),
    ],
    "Alexandria": [
        ("a1","Bibliotheca Alexandrina","history,art,culture","east",100,120,10,17),
        ("a2","Qaitbay Citadel","history,photography","west",100,90,9,16),
        ("a3","Montaza Gardens","nature,photography","east",100,120,9,18),
        ("a4","Corniche walk","beaches,nature,walking","east",0,60,8,20),
        ("a5","Anfoushi food district","food,seafood,culture","west",0,90,11,20),
        ("a6","Roman Amphitheatre","history,architecture","center",80,60,9,16),
        ("a7","Stanley waterfront","beaches,photography,walking","east",0,60,8,20),
    ],
    "Luxor": [
        ("l1","Karnak Temple","history,architecture","east",350,150,8,16),
        ("l2","Luxor Temple","history,photography","east",250,90,9,19),
        ("l3","Valley of the Kings","history,archaeology","west",450,150,8,16),
        ("l4","Colossi of Memnon","history,photography","west",0,45,8,17),
        ("l5","Luxor Museum","history,art","east",180,90,9,17),
        ("l6","Nile promenade","nature,walking","east",0,60,8,20),
        ("l7","Local market","shopping,culture,food","east",0,90,10,20),
    ],
}
HOTELS = {city: [
    (prefix+"h1", "Demo Budget Stay", zone, 650, 2),
    (prefix+"h2", "Demo Central Stay", zone, 1100, 2),
    (prefix+"h3", "Demo Family Stay", zone, 1500, 4),
] for city,prefix,zone in [("Cairo","c","center"),("Alexandria","a","east"),("Luxor","l","east")]}

def connect():
    # An in-memory SQL database seeded from reproducible fixtures (no write side effects).
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE attractions(id TEXT, city TEXT, name TEXT, tags TEXT, zone TEXT, ticket INT, duration INT, opens INT, closes INT)")
    db.execute("CREATE TABLE hotels(id TEXT, city TEXT, name TEXT, zone TEXT, nightly INT, capacity INT)")
    for city, rows in FIXTURES.items():
        db.executemany("INSERT INTO attractions VALUES(?,?,?,?,?,?,?,?,?)", [(r[0],city,*r[1:]) for r in rows])
    for city, rows in HOTELS.items():
        db.executemany("INSERT INTO hotels VALUES(?,?,?,?,?,?)", [(r[0],city,*r[1:]) for r in rows])
    return db

def attractions(city, interests=None, max_ticket=100000):
    with connect() as db:
        rows = db.execute("SELECT * FROM attractions WHERE city=? AND ticket<=?", (city,max_ticket)).fetchall()
    results = [Attraction(**(dict(row)|{"tags":row["tags"].split(",")})) for row in rows]
    terms={x.lower().strip() for x in (interests or [])}
    return sorted(results, key=lambda a:(-len(terms.intersection(a.tags)), a.ticket, a.id))

def hotels(city, max_nightly=100000):
    with connect() as db:
        rows=db.execute("SELECT * FROM hotels WHERE city=? AND nightly<=? ORDER BY nightly",(city,max_nightly)).fetchall()
    return [Hotel(**dict(row)) for row in rows]

def transport(from_zone, to_zone):
    same = from_zone == to_zone
    return Transport(minutes=15 if same else 45, cost_per_person=15 if same else 40)

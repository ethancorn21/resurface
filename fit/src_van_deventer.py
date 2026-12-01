"""Van Deventer's remaining town plans (task 204, GOAL.md point 4): the ~60 town plans of c. 1545-1565 that
pipeline/sources.py's deventer table does not cover (the six already hand-tied there - Gouda, Zwolle, Venlo,
Damme, Binche, Bergues - are NOT re-staged here; their canonical rows keep the sources.py hand-tie).

The Commons category "Maps by Jacob van Deventer" holds 70 subcategories: 66 town categories and 4 collection
categories (the BNE autographs, the Nationaal Archief, the RCE scans, and the BNE atlas with its per-town plate
subcategories). For every new town this module records the hand-checked facts (the QID verified against its
label, every P625 value, its P373, P131 and its enwiki link - a name search alone gives the wrong place, the
Barnard Castle trap), the one picture staged for it (the best full plan of the town's own Commons category),
and its machine-checkable evidence (task 200): the P373 category chain where the walk holds, else the caption
(the file names the town; the stored resolution is the verified site point, never a bare name-search hit),
else a documented drop in docs/lead_van_deventer.md.

usage: src_van_deventer.py --list              live: assert the 70 subcategories against the TOWNS table
       src_van_deventer.py --files [towns...]  live: the file inventory of the towns' categories (own files +
                                             subcategories at depth 1) and of the 4 collection categories (lead doc)
       src_van_deventer.py --verify [towns...] live: per town the QID fact sheet (discovery when the town has
                                             no QID yet, re-verification when it does; no args = the table)
       src_van_deventer.py --chain <town>      live: walk the town file category's parent chain up to the
                                             P373 category (depth cap 6) and print the via list
       src_van_deventer.py stage [--dry]      stage the verified towns into this task's own staging files
       src_van_deventer.py --check            offline: join the staged files and run fit/evidence.py's check
       src_van_deventer.py --golden           write tests/golden/src_van_deventer_sample.json

The live commands run under .venv/bin/python (commons -> aw needs numpy, absent from the system python3); the
module top stays stdlib-only. Staging writes only this task's files (append-only, idempotent on (site, title));
211 consolidates them into the canonical ones and builds the sites.
"""
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import catalog  # noqa: E402  stdlib-only; the site-id slug rule lives in one place (catalog.slug, the sources.py rule)

EXTRAS = os.path.join(ROOT, "data", "catalog", "extras_van_deventer.jsonl")
FILES = os.path.join(ROOT, "data", "commons", "files_van_deventer.jsonl")
CLASSIFIED = os.path.join(ROOT, "data", "commons", "classified_van_deventer.jsonl")
FILES_CANONICAL = os.path.join(ROOT, "data", "commons", "files.jsonl")
EXTRAS_CANONICAL = os.path.join(ROOT, "data", "catalog", "extras.jsonl")
SITES_CATALOG = os.path.join(ROOT, "data", "catalog", "sites.jsonl")
SITES_WEB = os.path.join(ROOT, "web", "data", "sites.json")
NO_BOOKS = os.path.join(ROOT, "data", "books", ".no-books")

CATALOG_PARENT = "Maps by Jacob van Deventer"
CHAIN_FETCH_CAP = 60
COLLECTIONS = [
    "Maps by Jacob van Deventer (Biblioteca Nacional de España)",
    "Maps by Jacob van Deventer (Nationaal Archief)",
    "Maps by Jacob van Deventer (Rijksdienst voor het Cultureel Erfgoed)",
    "Atlas des villes des Pays-Bas : 73 places levées entre 1550 et 1565 sur les ordres de Charles Quint et de Philippe II",
]

TOWNS = {
    "Aardenburg": dict(region="netherlands", cat="Map of Aardenburg by Jacob van Deventer",
                       qid="Q955", label="Aardenburg", lon=3.4453, lat=51.2744, p625=(3.445278, 51.274444),
                       place="Sluis", wikipedia="https://en.wikipedia.org/wiki/Aardenburg", p373="Aardenburg",
                       file="File:Aardenburg 1560.jpg"),
    "Alkmaar": dict(region="netherlands", cat="Maps of Alkmaar by Jacob van Deventer",
                    qid="Q972", label="Alkmaar", lon=4.7427, lat=52.6285, p625=(4.744, 52.6289),
                    place="North Holland", wikipedia="https://en.wikipedia.org/wiki/Alkmaar", p373="Alkmaar",
                    file="File:Kaart van Alkmaar en Oudorp door Jacob van Deventer 01.jpg"),
    "Amsterdam": dict(region="netherlands", cat="Maps of Amsterdam by Jacob van Deventer",
                      qid="Q727", label="Amsterdam", lon=4.8865, lat=52.3725, p625=(4.883333, 52.366667),
                      place="North Holland", wikipedia="https://en.wikipedia.org/wiki/Amsterdam", p373="Amsterdam",
                      file="File:Kaart van Amsterdam c1550 (City Map) Jacob van Deventer.jpg"),
    "Enkhuizen": dict(region="netherlands", cat="Map of Enkhuizen by Jacob van Deventer",
                      qid="Q9918", label="Enkhuizen", lon=5.286, lat=52.7025, p625=(5.283333, 52.7),
                      place="North Holland", wikipedia="https://en.wikipedia.org/wiki/Enkhuizen", p373="Enkhuizen",
                      file="File:Jacob van Deventer Enkhuizen 1558-1560.jpg"),
    "Goes": dict(region="netherlands", cat="Map of Goes by Jacob van Deventer",
                 qid="Q81220", label="Goes", lon=3.885, lat=51.5043, p625=(3.883333, 51.5),
                 place="Goes", wikipedia="https://en.wikipedia.org/wiki/Goes", p373="Goes",
                 file="File:Goes 1572 Bijkrt v Deventer.jpg"),
    "Groningen": dict(region="netherlands", cat="Map of Groningen (city) by Jacob van Deventer",
                      qid="Q749", label="Groningen", lon=6.571, lat=53.2197, p625=(6.5675, 53.218889),
                      place="Groningen (province)", wikipedia="https://en.wikipedia.org/wiki/Groningen",
                      p373="Groningen (city)", file="File:Jacob van Deventer - Groningen volledig.jpg"),
    "Groningen (province)": dict(region="netherlands", cat="Map of Groningen (province) by Jacob van Deventer",
                                 search="Groningen province",
                                 qid="Q752", label="Groningen", lon=6.7378, lat=53.2581, p625=(6.737778, 53.258056),
                                 place="Netherlands", wikipedia="https://en.wikipedia.org/wiki/Groningen_(province)",
                                 p373="Groningen (province)",
                                 note="a province map, not a town plan: a documented drop (no site, no picture); "
                                      "its two files are crops of the Friesland gewestkaart (the province of Groningen "
                                      "visible on it, and the Maria-ten-Hoorn abbey detail)"),
    "Haarlem": dict(region="netherlands", cat="Maps of Haarlem by Jacob van Deventer",
                    qid="Q9920", label="Haarlem", lon=4.634, lat=52.388, p625=(4.635556, 52.381389),
                    place="North Holland", wikipedia="https://en.wikipedia.org/wiki/Haarlem", p373="Haarlem",
                    file="File:Kaart van de stad Haarlem, waarop de kerken, kloosters, stadspoorten en "
                         "invalswegen staan aangegeven kartografisch document door Jacobus van Deventer vervaardigd "
                         "voor Filips II, Inventarisnummer NL-HlmNHA 1100 KNA006000046.JPG"),
    "Leeuwarden": dict(region="netherlands", cat="Map of Leeuwarden by Jacob van Deventer",
                       qid="Q25390", label="Leeuwarden", lon=5.793, lat=53.2007, p625=(5.783333, 53.2),
                       place="Friesland", wikipedia="https://en.wikipedia.org/wiki/Leeuwarden", p373="Leeuwarden",
                       note="drop: its only file (Ontstaan leeuwardendelen.jpg, 593x636) is a 1975 redrawn model "
                            "(J.R.G. Schuur) after Deventer's drawing, not the plan itself - lead doc"),
    "Middelburg": dict(region="netherlands", cat="Map of Middelburg by Jacob van Deventer",
                       qid="Q52101", label="Middelburg", lon=3.614, lat=51.5006, p625=(3.613611, 51.499722),
                       place="Zeeland", wikipedia="https://en.wikipedia.org/wiki/Middelburg,_Zeeland", p373="Middelburg",
                       note="drop: its only file (20154723 - RCE, 1942) is a detail crop of the stadhuis from the "
                            "RCE album; no full Middelburg plan on Commons - lead doc"),
    "Reimerswaal": dict(region="netherlands", cat="Map of Reimerswaal by Jacob van Deventer",
                        qid="Q2590944", label="Reimerswaal", lon=4.172486, lat=51.507539,
                        p625=(4.172486, 51.507539),
                        place="Zeeland", wikipedia="https://en.wikipedia.org/wiki/Reimerswaal_(city)",
                        p373="Reimerswaal", file="File:Reimerswaal 1560 Minuut v Deventer.jpg"),
    "Rotterdam": dict(region="netherlands", cat="Maps of Rotterdam by Jacob van Deventer",
                      qid="Q34370", label="Rotterdam", lon=4.4745, lat=51.9155, p625=(4.48, 51.92),
                      place="South Holland", wikipedia="https://en.wikipedia.org/wiki/Rotterdam", p373="Rotterdam",
                      file="File:Map of Rotterdam around 1560s by Jacob van Deventer.jpg",
                      date="circa 1560"),
    "Sluis": dict(region="netherlands", cat="Map of Sluis by Jacob van Deventer",
                  qid="Q10080", label="Sluis", lon=3.493, lat=51.347, p625=(3.5, 51.35),
                  place="Zeeland", wikipedia="https://en.wikipedia.org/wiki/Sluis", p373="Sluis",
                  file="File:Plattegrond van J. van Deventer, reproductie uit album Rijksdienst voor de Monumenten "
                       "Zorg te Zeist en Sint Anna ter Muiden - Sluis - 20201361 - RCE.jpg",
                  date="circa 1545-1565"),
    "The Hague": dict(region="netherlands", cat="Map of The Hague by Jacob van Deventer",
                      qid="Q36600", label="The Hague", lon=4.305, lat=52.079, p625=(4.31, 52.08),
                      place="South Holland", wikipedia="https://en.wikipedia.org/wiki/The_Hague", p373="The Hague",
                      file="File:1558, Den Haag. Jacob van Deventer.jpg"),
    "Utrecht": dict(region="netherlands", cat="Maps of Utrecht (city) by Jacob van Deventer", search="Utrecht",
                    qid="Q803", label="Utrecht", lon=5.1185, lat=52.091, p625=(5.121667, 52.090833),
                    place="Utrecht (province)", wikipedia="https://en.wikipedia.org/wiki/Utrecht",
                    p373="Utrecht (city)", file="File:Utrecht.jpg"),
    "Valkenburg": dict(region="netherlands", cat="Map of Valkenburg, Limburg by Jacob van Deventer",
                       qid="Q100076", label="Valkenburg", lon=5.83205, lat=50.86523, p625=(5.83205, 50.86523),
                       place="Limburg", p373="Valkenburg, Limburg",
                       file="File:Plattegrond van J. van Deventer, reproductie uit album Rijksdienst voor de "
                            "Monumenten Zorg te Zeist - Valkenburg - 20237999 - RCE.jpg",
                       date="circa 1545-1565"),
    "Gouda": dict(region="netherlands", cat="Map of Gouda by Jacob van Deventer", qid="Q84125", done=True),
    "Zwolle": dict(region="netherlands", cat="Map of Zwolle by Jacob van Deventer", qid="Q793", done=True),
    "Venlo": dict(region="netherlands", cat="Map of Venlo by Jacob van Deventer", qid="Q9777", done=True),
    "Ath": dict(region="belgium", cat="Map of Ath by Jacob van Deventer",
                qid="Q95096", label="Ath", lon=3.7769, lat=50.6311, p625=(3.776941, 50.631139),
                place="Arrondissement of Ath", wikipedia="https://en.wikipedia.org/wiki/Ath", p373="Ath",
                file="File:Ath - Deventer.jpg"),
    "Braine-le-Comte": dict(region="belgium", cat="Map of Braine-le-Comte by Jacob van Deventer",
                            qid="Q95129", label="Braine-le-Comte", lon=4.1361, lat=50.6097, p625=(4.136111, 50.609722),
                            place="Arrondissement of Soignies", wikipedia="https://en.wikipedia.org/wiki/Braine-le-Comte",
                            p373="Braine-le-Comte",
                            file="File:Braine-le-Comte - Deventer.jpg"),
    "Bruges": dict(region="belgium", cat="Maps of Bruges by Jacob van Deventer",
                   qid="Q12994", label="Bruges", lon=3.2242, lat=51.2089, p625=(3.224167, 51.208889),
                   place="Arrondissement of Bruges", wikipedia="https://en.wikipedia.org/wiki/Bruges",
                   p373="Bruges", file="File:Map of Bruges by Jacob van Deventer.jpg",
                   date="circa 1550"),
    "Brussels": dict(region="belgium", cat="Maps of Brussels by Jacob van Deventer",
                     qid="Q239", label="Brussels", lon=4.3517, lat=50.8467, p625=(4.351667, 50.846667),
                     place="Arrondissement of Brussels-Capital",
                     wikipedia="https://en.wikipedia.org/wiki/City_of_Brussels", p373="Brussels (municipality)",
                     file="File:Brussels map by Jacob van Deventer, Atlas des villes des Pays-Bas, 73 places levées, ca. 1555 (2) 01.png"),
    "Chimay": dict(region="belgium", cat="Map of Chimay by Jacob van Deventer",
                   qid="Q95380", label="Chimay", lon=4.3173, lat=50.0479, p625=(4.317334, 50.047927),
                   place="Arrondissement of Thuin", wikipedia="https://en.wikipedia.org/wiki/Chimay", p373="Chimay",
                   file="File:Chimay - Deventer.jpg"),
    "Chièvres": dict(region="belgium", cat="Map of Chièvres by Jacob van Deventer",
                     qid="Q95318", label="Chièvres", lon=3.8, lat=50.5833, p625=(3.8, 50.583333),
                     place="Arrondissement of Ath", wikipedia="https://en.wikipedia.org/wiki/Chièvres", p373="Chièvres",
                     file="File:Chièvres - Deventer.jpg"),
    "Enghien": dict(region="belgium", cat="Map of Enghien by Jacob van Deventer",
                    qid="Q666238", label="Enghien", lon=4.0411, lat=50.6956, p625=(4.041111, 50.695556),
                    place="Arrondissement of Soignies", wikipedia="https://en.wikipedia.org/wiki/Enghien", p373="Enghien",
                    file="File:Enghien - Deventer.jpg"),
    "Ghent": dict(region="belgium", cat="Map of Ghent by Jacob van Deventer",
                  qid="Q1296", label="Ghent", lon=3.7253, lat=51.0536, p625=(3.725278, 51.053611),
                  place="East Flanders", wikipedia="https://en.wikipedia.org/wiki/Ghent", p373="Ghent",
                  file="File:Ghent by Jacob Van Deventer, BN 1.jpg"),
    "Halle": dict(region="belgium", cat="Map of Halle by Jacob van Deventer",
                  qid="Q210003", label="Halle", lon=4.2372, lat=50.7361, p625=(4.237222, 50.736111),
                  place="Arrondissement of Halle-Vilvoorde",
                  wikipedia="https://en.wikipedia.org/wiki/Halle,_Belgium", p373="Halle (Belgium)",
                  file="File:Halle - Deventer.jpg"),
    "Kortrijk": dict(region="belgium", cat="Map of Kortrijk by Jacob van Deventer",
                     qid="Q12995", label="Kortrijk", lon=3.2658, lat=50.8275, p625=(3.265833, 50.8275),
                     place="Arrondissement of Kortrijk", wikipedia="https://en.wikipedia.org/wiki/Kortrijk",
                     p373="Kortrijk", file="File:Kortrijk, map by Jacob van Deventer.JPG"),
    "Lessines": dict(region="belgium", cat="Map of Lessines by Jacob van Deventer",
                     qid="Q667790", label="Lessines", lon=3.83, lat=50.7117, p625=(3.83, 50.7117),
                     place="Arrondissement of Soignies", wikipedia="https://en.wikipedia.org/wiki/Lessines",
                     p373="Lessines", file="File:Lessines - Deventer.jpg"),
    "Le Rœulx": dict(region="belgium", cat="Map of Le Rœulx by Jacob van Deventer",
                     qid="Q668861", label="Le Rœulx", lon=4.1116, lat=50.5036, p625=(4.1, 50.5),
                     place="Arrondissement of Soignies", wikipedia="https://en.wikipedia.org/wiki/Le_R%C5%93ulx",
                     p373="Le Roeulx",
                     file="File:Le Rœulx - Deventer.jpg"),
    "Leuze": dict(region="belgium", cat="Map of Leuze by Jacob van Deventer",
                  qid="Q667862", label="Leuze-en-Hainaut", lon=3.6167, lat=50.6, p625=(3.616667, 50.6),
                  place="Arrondissement of Tournai", wikipedia="https://en.wikipedia.org/wiki/Leuze-en-Hainaut",
                  p373="Leuze-en-Hainaut", file="File:Leuze - Deventer.jpg",
                  caption="Leuze"),
    "Mechelen": dict(region="belgium", cat="Map of Mechelen by Jacob van Deventer",
                     qid="Q162022", label="Mechelen", lon=4.4803, lat=51.0281, p625=(4.480278, 51.028056),
                     place="Arrondissement of Mechelen", wikipedia="https://en.wikipedia.org/wiki/Mechelen",
                     p373="Mechelen", file="File:Mechelen, Belgium, Deventer, 1550.png"),
    "Mons": dict(region="belgium", cat="Map of Mons by Jacob van Deventer",
                 qid="Q83407", label="Mons", lon=3.9525, lat=50.4547, p625=(3.9525, 50.454722),
                 place="County of Hainaut", wikipedia="https://en.wikipedia.org/wiki/Mons,_Belgium",
                 p373="Mons (Hainaut)", file="File:Mons (2) - Deventer.jpg"),
    "Ostend": dict(region="belgium", cat="Map of Ostend by Jacob van Deventer",
                   qid="Q12996", label="Ostend", lon=2.9194, lat=51.2258, p625=(2.919444, 51.225833),
                   place="Arrondissement of Ostend", wikipedia="https://en.wikipedia.org/wiki/Ostend",
                   p373="Ostend", file="File:Oostende map Jacob van Deventer.png"),
    "Saint-Ghislain": dict(region="belgium", cat="Map of Saint-Ghislain by Jacob van Deventer",
                           qid="Q668950", label="Saint-Ghislain", lon=3.8167, lat=50.45, p625=(3.816667, 50.45),
                           place="Arrondissement of Mons", wikipedia="https://en.wikipedia.org/wiki/Saint-Ghislain",
                           p373="Saint-Ghislain", file="File:Saint-Ghislain - Deventer.jpg"),
    "Soignies": dict(region="belgium", cat="Map of Soignies by Jacob van Deventer",
                     qid="Q462985", label="Soignies", lon=4.0667, lat=50.5667, p625=(4.066667, 50.566667),
                     place="Arrondissement of Soignies", wikipedia="https://en.wikipedia.org/wiki/Soignies",
                     p373="Soignies", file="File:Soignies - Deventer.jpg"),
    "Tournai": dict(region="belgium", cat="Map of Tournai by Jacob van Deventer",
                    qid="Q173219", label="Tournai", lon=3.3881, lat=50.6056, p625=(3.388056, 50.605556),
                    place="Arrondissement of Tournai", wikipedia="https://en.wikipedia.org/wiki/Tournai",
                    p373="Tournai", file="File:Tournai - Deventer.jpg"),
    "Aarschot": dict(region="belgium", cat="Maps of Aarschot by Jacob van Deventer",
                     qid="Q273442", label="Aarschot", lon=4.8333, lat=50.9842, p625=(4.8333, 50.9842),
                     place="Arrondissement of Leuven", wikipedia="https://en.wikipedia.org/wiki/Aarschot",
                     p373="Aarschot",
                     note="drop: both files carry page date 1570 ('Aarschot 1570.png', 5877x6291, a genuine autograph"
                          " with the town labelled 'Aersfot' on the Dijle, and its 1278x1024 jpg copy) - outside"
                          " the c. 1545-1565 drawing window: no site, no picture. Cross-checked against the"
                          " nl.wikipedia work list ('Aarschot, 1570', the Philip II period) - lead doc"),
    "Beaumont": dict(region="belgium", cat="Map of Beaumont by Jacob van Deventer",
                     qid="Q95100", label="Beaumont", lon=4.2383, lat=50.2355, p625=(4.2383115, 50.2355294),
                     place="Arrondissement of Thuin", wikipedia="https://en.wikipedia.org/wiki/Beaumont,_Belgium",
                     p373="Beaumont (Hainaut)",
                     file="File:Beaumont - Deventer.jpg"),
    "Oudenaarde": dict(region="belgium", cat="Maps of Oudenaarde by Jacob van Deventer",
                       qid="Q12992", label="Oudenaarde", lon=3.6, lat=50.85, p625=(3.6, 50.85),
                       place="Arrondissement of Oudenaarde", wikipedia="https://en.wikipedia.org/wiki/Oudenaarde",
                       p373="Oudenaarde",
                       file="File:Oudenaarde, map by Jacob van Deventer, Version Madrid.JPG"),
    "Damme": dict(region="belgium", cat="Map of Damme by Jacob van Deventer", qid="Q323408", done=True),
    "Binche": dict(region="belgium", cat="Map of Binche by Jacob van Deventer", qid="Q95121", done=True),
    "Aire-sur-la-Lys": dict(region="france", cat="Map of Aire-sur-la-Lys by Jacob van Deventer",
                            qid="Q259903", label="Aire-sur-la-Lys", lon=2.3967, lat=50.6386, p625=(2.396667, 50.638611),
                            place="Pas-de-Calais", wikipedia="https://en.wikipedia.org/wiki/Aire-sur-la-Lys",
                            p373="Aire-sur-la-Lys",
                            file="File:Aire-sur-la-Lys - Deventer.jpg"),
    "Arras": dict(region="france", cat="Map of Arras by Jacob van Deventer",
                  qid="Q131329", label="Arras", lon=2.78, lat=50.2892, p625=(2.78, 50.289167),
                  place="Pas-de-Calais", wikipedia="https://en.wikipedia.org/wiki/Arras", p373="Arras",
                  file="File:Arras (2) - Deventer.jpg"),
    "Avesnes-sur-Helpe": dict(region="france", cat="Map of Avesnes-sur-Helpe by Jacob van Deventer",
                              qid="Q217178", label="Avesnes-sur-Helpe", lon=3.9327, lat=50.1224, p625=(3.932676, 50.122394),
                              place="Nord", wikipedia="https://en.wikipedia.org/wiki/Avesnes-sur-Helpe",
                              p373="Avesnes-sur-Helpe",
                              file="File:Avesnes-sur-Helpe - Deventer.jpg"),
    "Bapaume": dict(region="france", cat="Map of Bapaume by Jacob van Deventer",
                    qid="Q317235", label="Bapaume", lon=2.8511, lat=50.1036, p625=(2.851111, 50.103611),
                    place="Pas-de-Calais", wikipedia="https://en.wikipedia.org/wiki/Bapaume", p373="Bapaume",
                    file="File:Bapaume - Deventer.jpg"),
    "Bavay": dict(region="france", cat="Map of Bavay by Jacob van Deventer",
                  qid="Q477176", label="Bavay", lon=3.7981, lat=50.2975, p625=(3.798056, 50.2975),
                  place="Nord", wikipedia="https://en.wikipedia.org/wiki/Bavay", p373="Bavay",
                  file="File:Bavay - Deventer.jpg"),
    "Bouchain": dict(region="france", cat="Map of Bouchain by Jacob van Deventer",
                     qid="Q632348", label="Bouchain", lon=3.3169, lat=50.2842, p625=(3.316944, 50.284167),
                     place="Nord", wikipedia="https://en.wikipedia.org/wiki/Bouchain", p373="Bouchain",
                     file="File:Bouchain - Deventer.jpg"),
    "Béthune": dict(region="france", cat="Map of Béthune by Jacob van Deventer",
                    qid="Q207145", label="Béthune", lon=2.6393, lat=50.531, p625=(2.639326, 50.53095),
                    place="Pas-de-Calais", wikipedia="https://en.wikipedia.org/wiki/B%C3%A9thune", p373="Béthune",
                    file="File:Béthune - Deventer.jpg"),
    "Cambrai": dict(region="france", cat="Map of Cambrai by Jacob van Deventer",
                    qid="Q181285", label="Cambrai", lon=3.2347, lat=50.1758, p625=(3.234722, 50.175833),
                    place="Nord", wikipedia="https://en.wikipedia.org/wiki/Cambrai", p373="Cambrai",
                    file="File:Cambrai - Deventer.jpg"),
    "Condé-sur-l'Escaut": dict(region="france", cat="Map of Condé-sur-l'Escaut by Jacob van Deventer",
                               search="Condé-sur-l'Escaut",
                               qid="Q494533", label="Condé-sur-l'Escaut", lon=3.5906, lat=50.4492,
                               p625=(3.590556, 50.449167),
                               place="Nord", wikipedia="https://en.wikipedia.org/wiki/Cond%C3%A9-sur-l%27Escaut",
                               p373="Condé-sur-l'Escaut",
                               file="File:Condé-sur-l'Escaut - Deventer.jpg"),
    "Douai": dict(region="france", cat="Map of Douai by Jacob van Deventer",
                  qid="Q193826", label="Douai", lon=3.0792, lat=50.3708, p625=(3.079167, 50.370833),
                  place="Nord", wikipedia="https://en.wikipedia.org/wiki/Douai", p373="Douai",
                  file="File:Douai (2) - Deventer.jpg"),
    "Gravelines": dict(region="france", cat="Map of Gravelines by Jacob van Deventer",
                       qid="Q323399", label="Gravelines", lon=2.1275, lat=50.9864, p625=(2.1275, 50.986389),
                       place="Nord", wikipedia="https://en.wikipedia.org/wiki/Gravelines", p373="Gravelines",
                       file="File:Gravelines - Deventer.jpg"),
    "Hesdin": dict(region="france", cat="Map of Hesdin by Jacob van Deventer",
                   qid="Q467366", label="Hesdin", lon=2.0367, lat=50.3742, p625=(2.036667, 50.374167),
                   place="Pas-de-Calais", wikipedia="https://en.wikipedia.org/wiki/Hesdin", p373="Hesdin",
                   file="File:Hesdin - Deventer.jpg"),
    "Landrecies": dict(region="france", cat="Map of Landrecies by Jacob van Deventer",
                       qid="Q632808", label="Landrecies", lon=3.69, lat=50.1256, p625=(3.69, 50.125556),
                       place="Nord", wikipedia="https://en.wikipedia.org/wiki/Landrecies", p373="Landrecies",
                       file="File:Landrecies - Deventer.jpg"),
    "Le Cateau-Cambrésis": dict(region="france", cat="Map of Le Cateau-Cambrésis by Jacob van Deventer",
                                qid="Q329103", label="Le Cateau-Cambrésis", lon=3.5411, lat=50.1053,
                                p625=(3.541111, 50.105278),
                                place="Nord", wikipedia="https://en.wikipedia.org/wiki/Le_Cateau-Cambr%C3%A9sis",
                                p373="Le Cateau-Cambrésis",
                                file="File:Le Cateau-Cambrésis - Deventer.jpg"),
    "Le Quesnoy": dict(region="france", cat="Map of Le Quesnoy by Jacob van Deventer",
                       qid="Q180067", label="Le Quesnoy", lon=3.6375, lat=50.2489, p625=(3.6375, 50.248889),
                       place="Nord", wikipedia="https://en.wikipedia.org/wiki/Le_Quesnoy", p373="Le Quesnoy",
                       file="File:Le Quesnoy - Deventer.jpg"),
    "Lille": dict(region="france", cat="Map of Lille by Jacob van Deventer",
                  qid="Q648", label="Lille", lon=3.0575, lat=50.6319, p625=(3.0575, 50.631944),
                  place="Nord", wikipedia="https://en.wikipedia.org/wiki/Lille", p373="Lille",
                  file="File:Lille (2) - Deventer.jpg"),
    "Maubeuge": dict(region="france", cat="Map of Maubeuge by Jacob van Deventer",
                     qid="Q138648", label="Maubeuge", lon=3.9725, lat=50.2769, p625=(3.9725, 50.276944),
                     place="Nord", wikipedia="https://en.wikipedia.org/wiki/Maubeuge", p373="Maubeuge",
                     file="File:Maubeuge - Deventer.jpg"),
    "Saint-Omer": dict(region="france", cat="Map of Saint-Omer by Jacob van Deventer",
                       qid="Q208793", label="Saint-Omer", lon=2.2608, lat=50.7483, p625=(2.260833, 50.748333),
                       place="Pas-de-Calais", wikipedia="https://en.wikipedia.org/wiki/Saint-Omer",
                       p373="Saint-Omer",
                       file="File:Saint-Omer (2) - Deventer.jpg"),
    "Thérouanne": dict(region="france", cat="Map of Thérouanne by Jacob van Deventer",
                       qid="Q261399", label="Thérouanne", lon=2.2589, lat=50.6367, p625=(2.258889, 50.636667),
                       place="Pas-de-Calais", wikipedia="https://en.wikipedia.org/wiki/Th%C3%A9rouanne",
                       p373="Thérouanne",
                       file="File:Thérouanne - Deventer.jpg"),
    "Valenciennes": dict(region="france", cat="Map of Valenciennes by Jacob van Deventer",
                         qid="Q163795", label="Valenciennes", lon=3.5233, lat=50.3581, p625=(3.523333, 50.358056),
                         place="Nord", wikipedia="https://en.wikipedia.org/wiki/Valenciennes", p373="Valenciennes",
                         file="File:Valenciennes (2) - Deventer.jpg"),
    "Vieil-Hesdin": dict(region="france", cat="Map of Vieil-Hesdin by Jacob van Deventer",
                         qid="Q1022768", label="Vieil-Hesdin", lon=2.0989, lat=50.3575, p625=(2.098889, 50.3575),
                         place="Pas-de-Calais", wikipedia="https://en.wikipedia.org/wiki/Vieil-Hesdin",
                         p373="Vieil-Hesdin",
                         file="File:Vieil-Hesdin - Deventer.jpg"),
    "Bergues": dict(region="france", cat="Map of Bergues by Jacob van Deventer", qid="Q244934", done=True),
    "Luxembourg City": dict(region="luxembourg", cat="Maps of Luxembourg City Jacob van Deventer",
                            search="Luxembourg City",
                            qid="Q1842", label="Luxembourg", lon=6.13, lat=49.6114, p625=(6.13, 49.611389),
                            place="Canton of Luxembourg", wikipedia="https://en.wikipedia.org/wiki/Luxembourg_City",
                            p373="Luxembourg City",
                            file="File:Luxemburg 1550 65 v Deventer.jpg", caption="Lutzenburg"),
}

CHAINS = {
    "Aardenburg": ["Old maps of Aardenburg", "Maps of Aardenburg", "Aardenburg"],
    "Alkmaar": ["Old maps of Alkmaar", "History of Alkmaar", "Alkmaar"],
    "Amsterdam": ["16th-century maps of Amsterdam", "Old maps of Amsterdam", "History of Amsterdam", "Amsterdam"],
    "Enkhuizen": ["Old maps of Enkhuizen", "Maps of Enkhuizen", "Geography of Enkhuizen", "Enkhuizen"],
    "Goes": ["Old maps of Goes", "History of Goes", "Goes"],
    "Groningen": ["Old maps of Groningen (city)", "History of Groningen (city)", "Groningen (city)"],
    "Haarlem": ["Old maps of Haarlem", "History of Haarlem", "Haarlem"],
    "Reimerswaal": ["Old maps of Reimerswaal", "History of Reimerswaal", "Reimerswaal"],
    "Rotterdam": ["16th-century maps of Rotterdam", "Old maps of Rotterdam", "History of Rotterdam", "Rotterdam"],
    "Sluis": ["Old maps of Sluis", "History of Sluis", "Sluis"],
    "The Hague": ["Old maps of The Hague", "History of The Hague", "The Hague"],
    "Utrecht": ["Old maps of Utrecht (city)", "History of Utrecht (city)", "Utrecht (city)"],
    "Ath": ["Maps of Ath city walls", "City walls of Ath", "Ath"],
    "Braine-le-Comte": ["Old maps of Braine-le-Comte", "Maps of Braine-le-Comte", "Braine-le-Comte"],
    "Bruges": ["16th-century maps of Bruges", "Old maps of Bruges", "History of Bruges", "Bruges"],
    "Chimay": ["Old maps of Chimay", "History of Chimay", "Chimay"],
    "Chi\u00e8vres": ["Old maps of Chièvres", "Maps of Chièvres", "Chièvres"],
    "Enghien": ["Old maps of Enghien", "Maps of Enghien", "Enghien"],
    "Ghent": ["16th-century maps of Ghent", "Old maps of Ghent", "Historical images of Ghent", "Ghent"],
    "Halle": ["Old maps of Halle", "Maps of Halle (Belgium)", "Halle (Belgium)"],
    "Kortrijk": ["Maps of Kortrijk city walls", "City walls of Kortrijk", "Kortrijk"],
    "Lessines": ["Old maps of Lessines", "Maps of Lessines", "Lessines"],
    "Le R\u0153ulx": ["Old maps of Le Rœulx", "Maps of Le Rœulx", "Le Roeulx"],
    "Leuze": ["Old maps of Leuze", "Maps of Leuze-en-Hainaut", "Geography of Leuze-en-Hainaut", "Leuze-en-Hainaut"],
    "Mechelen": ["Old maps of Mechelen", "History of Mechelen", "Mechelen"],
    "Mons": ["Maps of Mons city walls (Hainaut)", "City walls of Mons (Hainaut)", "Mons (Hainaut)"],
    "Ostend": ["Old maps of Ostend", "Maps of Ostend", "Ostend"],
    "Saint-Ghislain": ["Old maps of Saint-Ghislain", "Maps of Saint-Ghislain", "Saint-Ghislain"],
    "Soignies": ["Old maps of Soignies", "Maps of Soignies", "Geography of Soignies", "Soignies"],
    "Tournai": ["Old maps of Tournai", "History of Tournai", "Tournai"],
    "Beaumont": ["Old maps of Beaumont (Hainaut)", "Maps of Beaumont (Hainaut)", "Beaumont (Hainaut)"],
    "Oudenaarde": ["Old maps of Oudenaarde", "Maps of Oudenaarde", "Oudenaarde"],
    "Aire-sur-la-Lys": ["Old maps of Aire-sur-la-Lys", "Aire-sur-la-Lys"],
    "Arras": ["Old maps of Arras", "Maps of Arras", "Arras"],
    "Avesnes-sur-Helpe": ["Maps of Avesnes-sur-Helpe city walls", "City walls of Avesnes-sur-Helpe", "Avesnes-sur-Helpe"],
    "Bapaume": ["Maps of Bapaume city walls", "City walls of Bapaume", "Bapaume"],
    "Bavay": ["Old maps of Bavay", "History of Bavay", "Bavay"],
    "Bouchain": ["Old maps of Bouchain", "Bouchain"],
    "B\u00e9thune": ["Old maps of Béthune", "Maps of Béthune", "Béthune"],
    "Cambrai": ["Maps of Cambrai city walls (general)", "Maps of Cambrai city walls", "City walls of Cambrai", "Cambrai"],
    "Cond\u00e9-sur-l'Escaut": ["Old maps of Condé-sur-l'Escaut", "Maps of Condé-sur-l'Escaut", "Condé-sur-l'Escaut"],
    "Douai": ["Maps of Douai city walls", "City walls of Douai", "Douai"],
    "Gravelines": ["Maps of Gravelines city wall", "City walls of Gravelines", "Gravelines"],
    "Hesdin": ["Old maps of Hesdin", "History of Hesdin", "Hesdin"],
    "Landrecies": ["Old maps of Landrecies", "Landrecies"],
    "Le Cateau-Cambr\u00e9sis": ["Maps of Le Cateau-Cambrésis city wals", "City walls of Le Cateau-Cambrésis", "Le Cateau-Cambrésis"],
    "Le Quesnoy": ["Old maps of Le Quesnoy", "Le Quesnoy"],
    "Lille": ["Old maps of Lille", "History of Lille", "Lille"],
    "Maubeuge": ["Maps of Maubeuge city walls", "City walls of Maubeuge", "Maubeuge"],
    "Saint-Omer": ["Old maps of Saint-Omer", "Maps of Saint-Omer", "Saint-Omer"],
    "Th\u00e9rouanne": ["Old maps of Thérouanne", "Maps of Thérouanne", "Thérouanne"],
    "Valenciennes": ["Maps of Valenciennes city walls", "City walls of Valenciennes", "Valenciennes"],
    "Vieil-Hesdin": ["City walls of Vieil-Hesdin", "Vieil-Hesdin"],
    "Luxembourg City": ["Old maps of Luxembourg City", "Maps of Luxembourg City", "Geography of Luxembourg City", "Luxembourg City"],
}


def chain_of(town):
    """The verified category chain of the town's staged file (the CHAINS table, or an inline TOWNS "chain"): None
    when the walk failed - the town then rides the caption route."""
    return TOWNS[town].get("chain") or CHAINS.get(town)


def now():
    return time.strftime("%Y-%m-%d")


def _commons():
    import commons
    return commons


def _load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()] if os.path.exists(path) else []


def _datavalues(claims):
    return [x["mainsnak"]["datavalue"]["value"] for x in claims if "datavalue" in x.get("mainsnak", {})]


def _ids(claims):
    return [v.get("id") for v in _datavalues(claims) if isinstance(v, dict) and v.get("id")]


def known_sites():
    """{qid: site id} over the built sites, the catalog and the extras (a source never makes a second site for a
    place: a town whose QID is already cataloged gets its picture row under that existing site id, no new row)."""
    out = {}
    for p in (SITES_CATALOG, EXTRAS_CANONICAL):
        for s in _load(p):
            if s.get("qid") and s["qid"] not in out:
                out[s["qid"]] = s["id"]
    for s in json.load(open(SITES_WEB, encoding="utf-8"))["sites"]:
        if s.get("qid") and s["qid"] not in out:
            out[s["qid"]] = s["id"]
    return out


def stageable():
    """The towns this task stages: verified (a QID and a picture recorded), not one of the six done."""
    return [t for t, d in TOWNS.items() if d.get("qid") and d.get("file") and not d.get("done")]


def list_categories():
    """Live: the subcategories of CATALOG_PARENT must be exactly the 66 town categories + the 4 collections
    (renames or new categories fail loud: the TOWNS table is the assertion constant)."""
    c = _commons()
    subs = [t.split(":", 1)[1] for t in c.members(CATALOG_PARENT, "subcat")]
    expect = set(t["cat"] for t in TOWNS.values()) | set(COLLECTIONS)
    if set(subs) != expect:
        print(f"checked {now()}: {len(subs)} subcategories (expected {len(expect)})")
        print("added (not in the table):", sorted(set(subs) - expect))
        print("missing (in the table):  ", sorted(expect - set(subs)))
        raise SystemExit(1)
    print(f"checked {now()}: {len(subs)} subcategories of {CATALOG_PARENT} "
          f"({len(TOWNS)} town categories + {len(COLLECTIONS)} collections) - matches the table")


def _search_candidates(c, town, t):
    """The Wikidata search candidates for the town (label-based search, the R1 recipe): the query is the town
    key, parenthesized qualifiers stripped, an explicit "search" key wins (Groningen province, Utrecht)."""
    name = t.get("search") or re.sub(r"\s*\(.*?\)", "", town).strip()
    d = c.get(c.WD, {"action": "wbsearchentities", "search": name, "language": "en", "limit": "5"})
    return [(e["id"], e.get("label") or e.get("description", {}).get("en", {}).get("value", ""))
            for e in d.get("search", [])]


def verify_qids(only=None):
    """Live: per town the QID fact sheet. Discovery (no qid recorded): the search candidates with their label,
    P625, P373, P131, enwiki - the hand check picks the right item and records it in TOWNS. Re-verification
    (a qid recorded, or no args = the whole table): the recorded item's facts plus the distance from every P625
    to the table point, the P373 match, and the first name-search hit with coordinates (the resolution a bare
    record --live would store; >50 km away is the trap)."""
    import evidence
    c = _commons()
    towns = list(only) if only else [t for t in TOWNS if TOWNS[t].get("qid")]
    for town in towns:
        if town not in TOWNS:
            raise SystemExit(f"unknown town {town!r} (not a TOWNS key)")
    search = {}
    for town in towns:
        search[town] = _search_candidates(c, town, TOWNS[town])
    qids = sorted({q for cands in search.values() for q, _ in cands}
                 | {TOWNS[t]["qid"] for t in towns if TOWNS[t].get("qid")})
    ents = {}
    for i in range(0, len(qids), 50):
        ents.update(c.get(c.WD, {"action": "wbgetentities", "ids": "|".join(qids[i:i + 50]),
                                 "props": "claims|sitelinks|labels", "languages": "en"}).get("entities", {}))
    p131s = sorted({i for q, e in ents.items() for i in _ids(e.get("claims", {}).get("P131", []))})
    labels = {}
    for i in range(0, len(p131s), 50):
        d = c.get(c.WD, {"action": "wbgetentities", "ids": "|".join(p131s[i:i + 50]),
                         "props": "labels", "languages": "en"})
        labels.update({k: v.get("labels", {}).get("en", {}).get("value") for k, v in d.get("entities", {}).items()})
    print(f"checked {now()} - {len(towns)} towns (Wikidata)")
    for town in towns:
        t = TOWNS[town]
        if not t.get("qid"):
            print(f"  {town} (no QID yet): search candidates with P625 or enwiki:")
            for q, lab in search.get(town, []):
                e = ents.get(q) or {}
                cl = e.get("claims", {})
                p625 = [(v["longitude"], v["latitude"]) for v in _datavalues(cl.get("P625", [])) if v]
                if not p625 and not e.get("sitelinks", {}).get("enwiki"):
                    continue
                print(f"    {q}  {e.get('labels', {}).get('en', {}).get('value', lab)!r}"
                      f"  P625 {p625}  P373 {_datavalues(cl.get('P373', []))}"
                      f"  P131 {[labels.get(i) for i in _ids(cl.get('P131', []))]}"
                      f"  enwiki {e.get('sitelinks', {}).get('enwiki', {}).get('title')!r}")
            continue
        e = ents.get(t["qid"]) or {}
        cl = e.get("claims", {})
        p625 = [(v["longitude"], v["latitude"]) for v in _datavalues(cl.get("P625", [])) if v]
        en = e.get("labels", {}).get("en", {}).get("value", "")
        tbl = t.get("label")
        have_pt = "lon" in t and "lat" in t
        print(f"  {town}  {t['qid']}  {en!r}" + (f"  (table: {tbl!r})" if tbl is not None else "")
              + ("" if tbl is None or not en or en.lower() == tbl.lower() else "   <- LABEL CHECK"))
        for lon, lat in p625:
            if have_pt:
                dist = evidence.hav_m(lon, lat, t["lon"], t["lat"])
                flag = "" if dist <= 50e3 else f"   <- a P625 is {dist / 1000:.0f} km from the table point (recorded)"
                print(f"      P625: ({lon}, {lat})  table point ({t['lon']}, {t['lat']}), {dist / 1000:.2f} km{flag}")
            else:
                print(f"      P625: ({lon}, {lat})  (no table point here: recorded in pipeline/sources.py)")
        p373 = _datavalues(cl.get("P373", []))
        ok = ("ok" if p373 and p373[0] == t["p373"] else f"MISMATCH (table: {t['p373']!r})") if t.get("p373") else "(none recorded)"
        print(f"      P373: {p373}  ({ok})   P131: {[labels.get(i) for i in _ids(cl.get('P131', []))]}"
              f"  (table place: {t.get('place')!r})")
        print(f"      enwiki: {e.get('sitelinks', {}).get('enwiki', {}).get('title')!r}  (table: {t.get('wikipedia')!r})")
        for q, _ in search.get(town, []):
            p = [(v["longitude"], v["latitude"]) for v in _datavalues((ents.get(q) or {}).get("claims", {}).get("P625", [])) if v]
            if p:
                flag = ""
                if have_pt:
                    d = evidence.hav_m(p[0][0], p[0][1], t["lon"], t["lat"])
                    flag = "" if d <= 50e3 else f"   <- TRAP: a name search would resolve {q} {d / 1000:.0f} km away"
                print(f"      search: first hit with P625 is {q} "
                      f"{(ents.get(q) or {}).get('labels', {}).get('en', {}).get('value')!r} ({p[0]}){flag}")
                break
    return 0


def town_files(only=None):
    """Live: the file inventory of the towns' categories (the lead-doc material and the source of the one staged
    picture per town): each file with its size, mime, date and description, plus which other town categories
    also hold it (misfiled files: a file in two town categories maps to its true town by its own title/desc,
    the R5 cases). A town category's own subcategories are inventoried at depth 1 and tagged [sub: ...] -
    the BNE atlas keeps its per-place plate subcategories inside the towns' categories (verified 2026-10-11:
    Landrecies's 5 plates, the only one so far). After the towns: the 4 collection categories, the same line
    format (the BNE autographs, the NA and the RCE scans flat; the BNE atlas at depth 1); a collection file
    that also sits in an inventoried town category gets the [also in: ...] tag - the R5 cross reference (a
    copy of, or a better scan of, the town's own plan)."""
    c = _commons()
    towns = list(only) if only else list(TOWNS)
    per, seen = {}, {}
    for town in towns:
        cat = TOWNS[town]["cat"]
        files = [(None, f) for f in c.members(cat, "file")]
        for sub in c.members(cat, "subcat"):
            name = sub.split(":", 1)[1]
            files += [(name[len(cat):].strip() or name, f) for f in c.members(name, "file")]
        per[town] = files
        for _, f in files:
            seen.setdefault(f, set()).add(town)
    cols = {}
    for col in COLLECTIONS:
        files = [(None, f) for f in c.members(col, "file")]
        for sub in c.members(col, "subcat"):
            name = sub.split(":", 1)[1]
            files += [(name, f) for f in c.members(name, "file")]
        cols[col] = files
    titles = sorted({f for fl in per.values() for _, f in fl} | {f for fl in cols.values() for _, f in fl})
    meta = c.info(titles) if titles else {}
    for town in towns:
        print(f"  {town}:")
        for sub, f in per[town]:
            m = meta.get(f) or {}
            tag = f"  [sub: {sub}]" if sub else ""
            extra = f"  [also in: {', '.join(sorted(seen[f] - {town}))}]" if len(seen[f]) > 1 else ""
            print(f"    {f}{tag}  {m.get('w')}x{m.get('h')} {m.get('mime')}  date {m.get('date')!r}"
                  f"  {m.get('desc', '')[:120]!r}{extra}")
    print(f"collections (checked {now()}):")
    for col in COLLECTIONS:
        print(f"  {col}:")
        for sub, f in cols[col]:
            m = meta.get(f) or {}
            tag = f"  [sub: {sub}]" if sub else ""
            extra = f"  [also in: {', '.join(sorted(seen.get(f, ())))}]" if f in seen else ""
            print(f"    {f}{tag}  {m.get('w')}x{m.get('h')} {m.get('mime')}  date {m.get('date')!r}"
                  f"  {m.get('desc', '')[:120]!r}{extra}")


def cat_chain(town):
    """Live: walk the parents of the town file's category (the town's van Deventer category) up to the town's
    P373 category: BFS over the category page's containing categories (prop=categories), town-name parents
    first (they shorten the walk), depth cap 6, CHAIN_FETCH_CAP fetches, a visited set. Prints the walked via
    list as JSON (record it in the CHAINS table: via[-1] == the P373 string, the file category NOT in via -
    check_category re-verifies the shape, the walk is the verification), or reports the failed walk (the town
    then rides the caption route)."""
    c = _commons()
    t = TOWNS[town]
    if not t.get("p373"):
        raise SystemExit(f"{town}: no p373 recorded yet (--verify first)")
    target = t["p373"]
    start = t.get("filecat") or t["cat"]
    queue, visited = [start], set()
    via = {start: []}
    fetches, depth = 0, 0
    while queue and depth <= 6:
        nxt = []
        for cat in queue:
            if cat == target:
                chain = via[cat]
                print(f"{town}: chain holds ({len(chain)} hops): {start} -> " + " -> ".join(chain))
                print("record: \"chain\": " + json.dumps(chain))
                return chain
            if fetches >= CHAIN_FETCH_CAP:
                break
            d = c.get(c.CM, {"action": "query", "titles": "Category:" + cat,
                             "prop": "categories", "cllimit": "500"})
            if "error" in d or d.get("warnings"):
                raise SystemExit(f"{cat}: API shape change - the walk is not verified: "
                                 f"{d.get('error') or d.get('warnings')}")
            fetches += 1
            parents = [pc.get("title", "").split(":", 1)[-1]
                       for p in d.get("query", {}).get("pages", {}).values()
                       for pc in p.get("categories", [])]
            for p in sorted(parents, key=lambda n: (t.get("label") or town).lower() not in n.lower()):
                if p not in visited:
                    visited.add(p)
                    via[p] = via[cat] + [p]
                    nxt.append(p)
        print(f"  {town} level {depth}: queue {len(queue)}, next {len(nxt)}, fetches {fetches}", flush=True)
        queue, depth = nxt, depth + 1
    if target in visited:
        chain = via[target]
        if len(chain) <= 6:
            print(f"{town}: chain holds ({len(chain)} hops): {start} -> " + " -> ".join(chain))
            print("record: \"chain\": " + json.dumps(chain))
            return chain
        print(f"{town}: {target!r} sits {len(chain)} hops out, beyond the depth cap (the caption route)")
    elif fetches >= CHAIN_FETCH_CAP:
        print(f"{town}: walk capped at {CHAIN_FETCH_CAP} fetches without reaching {target!r} (the caption route)")
    else:
        print(f"{town}: no chain from {start} to {target} within 6 hops (the caption route)")
    return None


def _site_row(town, t):
    sid = catalog.slug(town) + "-" + t["qid"].lower()
    row = {"id": sid, "qid": t["qid"], "name": town, "lon": t["lon"], "lat": t["lat"],
           "region": t["region"], "kind": "town", "aerial_ok": True, "source": "fit/src_van_deventer.py"}
    if t.get("place"):
        row["place"] = t["place"]
    if t.get("wikipedia"):
        row["wikipedia"] = t["wikipedia"]
    return row


def evidence_for(town, m):
    """The offline evidence for the town's staged file (task 200's stored shapes): the category route when the
    walked chain is recorded (the file category runs to the town's P373 category), else the caption route (the
    file names the town; the stored resolution is the verified site point itself - record --live would take the
    first name-search hit instead, the trap), else None (a documented drop, never staged)."""
    import books_match
    t = TOWNS[town]
    chain = chain_of(town)
    if chain:
        return {"rec": "evidence/1", "kind": "category", "checked": now(),
                "site_cat": t["p373"], "file_cat": t["cat"], "via": chain}
    named = t.get("caption") or t.get("label") or town
    hay = books_match.norm(t["file"] + " " + (m.get("desc") or ""))
    if books_match.norm(named) not in hay:
        return None
    return {"rec": "evidence/1", "kind": "caption_coords", "checked": now(),
            "named_place": named, "place_qid": t["qid"], "place_label": t.get("label") or named,
            "place_lon": t["lon"], "place_lat": t["lat"],
            "site_lon": t["lon"], "site_lat": t["lat"], "dist_m": 0.0}


def stage(dry=False):
    """Stage every verified town (a QID, the one picture, and the evidence route) into this task's own staging
    files (append-only, idempotent on (site, title)); 211 consolidates them. Drift fails loud: a title that
    vanished from Commons, or a file commons.keep() would drop (a detail crop or a photo: record the drop in
    docs/lead_van_deventer.md instead)."""
    c = _commons()
    known = known_sites()
    have = {(r.get("site"), r.get("title")) for r in _load(FILES)}
    staged_ids = {s["id"] for s in _load(EXTRAS)}
    titles = [TOWNS[t]["file"] for t in stageable()]
    meta = c.info(titles) if titles else {}
    new_sites, new_files, new_cls, to_build = [], [], [], []
    for town in stageable():
        t = TOWNS[town]
        sid = known.get(t["qid"]) or _site_row(town, t)["id"]
        if known.get(t["qid"]) is None and sid not in staged_ids:
            new_sites.append(_site_row(town, t))
            staged_ids.add(sid)
            to_build.append(sid)
        if (sid, t["file"]) in have:
            continue
        m = meta.get(t["file"]) or {}
        if not m.get("url"):
            raise SystemExit(f"not on Commons (title changed?): {t['file']}")
        want = t.get("date")
        if want and c.year_of(t["file"], m) != c.year_of(t["file"], {"date": want}):
            m = dict(m, date=want, date_commons=m.get("date"))
        if not c.keep(t["file"], m):
            raise SystemExit(f"commons.keep() would drop {t['file']!r}: fix the table or record the drop "
                             f"in docs/lead_van_deventer.md")
        if not evidence_for(town, m):
            raise SystemExit(f"{town}: no evidence route (chain missing and the file does not name the town) - "
                             f"pick a file that does, or record the drop in docs/lead_van_deventer.md")
        f = {"site": sid, "qid": t["qid"], "title": t["file"], "year": c.year_of(t["file"], m),
             "wd_plan": False, "cat": t["p373"] if chain_of(town) else None,
             "name": f"{t.get('label') or town}, town plan by Jacob van Deventer",
             "by": "fit/src_van_deventer.py", **m}
        f["evidence"] = evidence_for(town, m)
        new_files.append(f)
        new_cls.append({"site": sid, "title": t["file"], "p_plan": 1.0, "p_birdseye": 0.0, "p_photo": 0.0,
                        "by": "hand"})
    print(f"staged: {len(new_sites)} new sites, {len(new_files)} new pictures")
    for s in new_sites:
        print("   ", s["id"], s["lon"], s["lat"], s.get("place"))
    if to_build:
        print("build (211):", ",".join(to_build))
    if dry:
        return
    if new_sites:
        with open(EXTRAS, "a", encoding="utf-8") as f:
            for s in new_sites:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")
    if new_files:
        with open(FILES, "a", encoding="utf-8") as f:
            for r in new_files:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if new_cls:
        with open(CLASSIFIED, "a", encoding="utf-8") as f:
            for r in new_cls:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _canon_norm(r):
    """Row identity under the 211 merge rule (the same norm fit/merge.py uses on the line): key order and
    ASCII escaping don't matter, content does."""
    return json.dumps(r, sort_keys=True, ensure_ascii=False)


def check_staged():
    """Offline (no network): join the staged files (every file row names a staged or existing site, a staged
    id/QID is a problem only when a DIFFERENT site holds it (the module's own rows already merged by 211 are
    a no-op, not a collision), the six done towns are not re-staged, every staged site has a picture,
    (site, title) unique, a staged row whose key is in the canonical files.jsonl must be identical to the
    canonical row (211's first-row-wins merge) - a same-key different row still fails loud, the file rows
    agree with the TOWNS table, classified rows 1:1) and run fit/evidence.py's check over the staged rows.
    Returns the exit code (0 iff no problem, no FAIL)."""
    import evidence
    files = _load(FILES)
    sites = _load(EXTRAS)
    cls = _load(CLASSIFIED)
    known = known_sites()
    problems = []
    staged_ids = {s["id"] for s in sites}
    if staged_ids & (set(known.values()) - staged_ids):
        problems.append(f"staged site ids collide with existing sites: {sorted(staged_ids & (set(known.values()) - staged_ids))}")
    for s in sites:
        if s.get("qid") in known and known[s["qid"]] != s["id"]:
            problems.append(f"staged site {s['id']} re-uses existing QID {s['qid']} ({known[s['qid']]})")
    done = {TOWNS[t]["qid"] for t in TOWNS if TOWNS[t].get("done")}
    if done & {s.get("qid") for s in sites}:
        problems.append(f"the six done towns are re-staged: {sorted(done & {s.get('qid') for s in sites})}")
    pics = {s["id"]: 0 for s in sites}
    valid = set(pics) | set(known.values())
    town_of = {}
    for tn, td in TOWNS.items():
        if td.get("qid") and "lon" in td and not td.get("done"):
            town_of[_site_row(tn, td)["id"]] = tn
            if known.get(td["qid"]):
                town_of[known[td["qid"]]] = tn
    seen, canonical = set(), {}
    for r in _load(FILES_CANONICAL):
        k = (r.get("site"), r.get("title"))
        if k not in canonical:
            canonical[k] = _canon_norm(r)
    for r in files:
        sid = r.get("site")
        if sid not in valid:
            problems.append(f"file row names a site that is neither staged nor existing: {sid!r} ({r.get('title')!r})")
            continue
        if sid in pics:
            pics[sid] += 1
        k = (sid, r.get("title"))
        if k in seen:
            problems.append(f"duplicate staged row {k}")
        if k in canonical and canonical[k] != _canon_norm(r):
            problems.append(f"staged title already in the canonical files.jsonl: {k}")
        seen.add(k)
        town = town_of.get(sid)
        if town and r.get("qid") != TOWNS[town]["qid"]:
            problems.append(f"file row {k} carries QID {r.get('qid')}, the table has {TOWNS[town]['qid']}")
        if town and r.get("title") != TOWNS[town].get("file"):
            problems.append(f"file row {k} is not the table's file for {town}")
    for sid in pics:
        if not pics[sid]:
            problems.append(f"staged site {sid} has no staged picture")
    if {(r.get("site"), r.get("title")) for r in cls} != seen:
        problems.append("the classified rows are not 1:1 with the staged file rows")
    for p in problems:
        print("join:", p)
    code, text = evidence.check(FILES, NO_BOOKS, catalog=EXTRAS)
    print(text)
    return 1 if problems else code


def _norm(rows):
    """The rows for the golden file: keys sorted by the dump, "checked" and "date_commons" normalized (they vary
    with the staging date)."""
    out = []
    for r in rows:
        r = dict(r)
        if isinstance(r.get("date_commons"), str):
            r["date_commons"] = "0000-00-00"
        ev = r.get("evidence")
        if isinstance(ev, dict) and ev.get("checked"):
            r["evidence"] = dict(ev, checked="0000-00-00")
        out.append(r)
    return out


def golden(path=None):
    """Write tests/golden/src_van_deventer_sample.json: a sample of the staged rows - the first two towns per
    evidence kind (category, then caption_coords, in the TOWNS order) - plus the full staged row counts.
    Regenerate only for an intended change."""
    p = path or os.path.join(ROOT, "tests", "golden", "src_van_deventer_sample.json")
    files = _load(FILES)
    sites = _load(EXTRAS)
    cls = _load(CLASSIFIED)
    known = known_sites()
    files_by_site = {r.get("site"): r for r in files}
    row_of = {}
    for town, t in TOWNS.items():
        if t.get("qid") and t.get("file") and not t.get("done"):
            row_of[town] = files_by_site.get(known.get(t["qid"]) or _site_row(town, t)["id"])
    picks = []
    for kind in ("category", "caption_coords"):
        picks += [t for t in TOWNS if (row_of.get(t) or {}).get("evidence", {}).get("kind") == kind][:2]
    picked_titles = {TOWNS[t]["file"] for t in picks}
    out = {"count": {"extras": len(sites), "files": len(files), "classified": len(cls)},
           "extras": _norm([s for s in sites if any(r.get("site") == s["id"] and r.get("title") in picked_titles
                                                   for r in files)]),
           "files": _norm([r for r in files if r.get("title") in picked_titles]),
           "classified": _norm([c for c in cls if c.get("title") in picked_titles])}
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote", p)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("stage",):
        stage("--dry" in a)
    elif a[0] == "--list":
        list_categories()
    elif a[0] == "--files":
        town_files(a[1:] or None)
    elif a[0] == "--verify":
        raise SystemExit(verify_qids(a[1:] or None))
    elif a[0] == "--chain":
        if len(a) < 2:
            raise SystemExit(__doc__.split("usage:")[1].strip())
        cat_chain(a[1])
    elif a[0] == "--check":
        raise SystemExit(check_staged())
    elif a[0] == "--golden":
        golden()
    else:
        raise SystemExit(__doc__.split("usage:")[1].strip())

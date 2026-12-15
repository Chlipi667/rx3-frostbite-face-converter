# RX3 Frostbite Face Converter v0.6.0

Konwersja głowy, oczu, włosów i haircapu z FIFA 14–16 do trzech plików FBX ze szkieletem FC 26.

**[Pobierz dodatek do Blendera 5.2 / 5.3](https://github.com/Chlipi667/rx3-frostbite-face-converter/raw/main/RX3_Face_Importer.zip)**

## Instalacja i aktualizacja

1. Pobierz powyższą paczkę RX3_Face_Importer.zip. W **Edit → Preferences → Add-ons → Install from Disk** wybierz ZIP, zezwól na zastąpienie poprzedniej wersji i włącz **RX3 Frostbite Face Converter**.
2. W trybie Object Mode sprawdź nazwę polecenia **File → Import → Convert RX3 to FC 26 (v0.6.0)**. Jest też dostępne w **File → Export**. Jeżeli po aktualizacji nadal widzisz polecenie bez numeru, zamknij wszystkie okna Blendera i uruchom go ponownie.
3. Do pełnej konwersji użyj tego polecenia bez wcześniejszego importowania siatek. Wybierz pusty katalog wynikowy. Po eksporcie dodatek zaznaczy wszystkie utworzone siatki i poda liczbę części w każdym FBX.

**RX3 Preview Only (v0.6.0)** służy wyłącznie do podglądu geometrii i UV. Rozpoznaje nazwy FC 26, importuje oczy z head RX3 i domyślnie wyszukuje pasujący hairlod przy imporcie hair RX3. Podgląd nie generuje dodatkowych LOD-ów ani wag. Wygładzanie Shade Smooth jest stosowane na wszystkich siatkach źródłowych przed konwersją.

Każda część trafia do osobnego obiektu z numerem od zera. Importer zachowuje kolejność części bez zgadywania, która jest haircapem. Pozycje przelicza na (x, -z, y)/100, UV na (u, 1-v). Import legacy zachowuje tylko geometrię i warstwy UV. Konwersja wykorzystuje wagi i szkielet z referencyjnej głowy FC 26.

Zakres eksperymentalny obejmuje nieskompresowane pliki RX3l z jednym strumieniem na część i odpowiadającymi sobie sekcjami opisu, wierzchołków i indeksów. Brak obsługi chunkzip i RX3b. Format opracowano na podstawie analizy fifa3D_main.py i fifa3D_functions.py z FIFA 3D Importer/Exporter 0.70.0a (Death GOD 7, arti-10). Implementacja niezależna od FIFA Tools i .NET.

Testy na danych syntetycznych wymagają Pythona 3.13 z bpy 5.2.5 lub 5.3.1. Uruchom z katalogu repozytorium polecenie `python -B test_rx3.py`. Komunikat o błędnym indeksie jest częścią testu wycofania importu. Test integracyjny uruchom przez `python check_fabianski.py "ścieżka/FABIAŃSKI"` po rozpakowaniu archiwum. Potrzebne są podfoldery 14, 15, 16 i 26. Dane referencyjne nie wchodzą w skład dodatku.

Budowa paczki z katalogu repozytorium przez `zip RX3_Face_Importer.zip rx3_face/*.py`.

## Konwersja do FC 26

W Blenderze 5.2 lub 5.3 w nowej scenie w trybie obiektowym wybierz **File → Export → Convert RX3 to FC 26 (v0.6.0)**. Podaj head RX3, hair RX3 (z haircapem), hairlod RX3, referencyjny FBX głowy FC 26 oraz pusty katalog. Dodatek wybiera największą siatkę head_mat: i zachowuje jej szkielet. Po konwersji ukrywa referencyjne siatki. Alternatywnie po pobraniu źródeł:

```
blender --background --factory-startup --python-exit-code 1 --python convert_fc26.py -- head.rx3 hair.rx3 reference.fbx output
```

Pole Hair LOD RX3 można zostawić puste, jeśli plik hairlod_ID_0_0.rx3 leży obok hair_ID_0_0.rx3 lub w sąsiednim katalogu hairlod. CLI przyjmuje po katalogu wyjściowym opcjonalne argumenty w kolejności tryb wag, ścieżka hairlod, rocznik (np. `NEAREST hairlod.rx3 16`).

### Struktura eksportu

ID pochodzi z nazwy head_ID_0.rx3. Wszystkie siatki RX3 otrzymują Shade Smooth podczas importu.

| Plik | Nazwa obiektu | LOD |
| --- | --- | --- |
| head.fbx | head_mat:head_ID_0_0_mesh_lod | .000, .001, .002 |
| head.fbx | eyes_mat:head_ID_0_0_mesh_lod | .000, .001 |
| hair.fbx | hair_mat:hair_ID_0_0_mesh_lod | .000, jeśli obecny |
| hair.fbx | hairlod_mat:hair_ID_0_0_mesh_lod | .001 lub .000 bez hair_mat |
| haircap.fbx | haircap_mat:haircap_ID_0_0_mesh_lod | .000 |

Pojedynczą siatkę w hair RX3 traktujemy jako haircap. Przy dwóch siatkach pierwsza to włosy, druga to haircap. Niższe LOD-y głowy i oczu powstają przez Decimate z docelowymi liczbami 1410 i 636 trójkątów dla głowy oraz 32 dla oczu. Wynik może różnić się o kilka trójkątów. Włosy LOD pochodzą bezpośrednio z hairlod RX3.

### Pozycja i skala przed konwersją

| Gra | Przesunięcie Y | Skala głowy, oczu, włosów, Hair LOD i haircapu |
| --- | --- | --- |
| FIFA 14 | −0,02787 m | 1,055041116 |
| FIFA 15 | 0 | 1,055041116 |
| FIFA 16 | 0 | 1 |

Tryb Auto rozpoznaje FIFA 16 po drugiej mapie UV oczu. Przy jednej mapie odróżnia FIFA 14 (i0 w 4u8) od FIFA 15 (4u16). Dla zmodyfikowanych RX3 wybierz rocznik ręcznie. Podgląd pozostawia surową geometrię.

Po przesunięciu całego zestawu skalujemy go wokół XYZ (0, −0,05095, 1,7158) m. Punkt i skala wynikają z porównania górnej części głowy oraz wysokości czubka Fabiańskiego w FIFA 15 i 16. Maska przypisana do UV chroni 214 punktów szyi, a w obszarze przejściowym stopniuje skalę na 271 punktach. Nie zmieniamy oryginalnej topologii LOD 0. Konwersja zatrzyma się, jeśli w starszej głowie zabraknie punktów UV wymaganych przez maskę. Kalibrację sprawdzono na jednym zawodniku. Tabelę można odtworzyć poleceniem `python calibrate_neck.py 15/head_164835_0.rx3 16/head_164835_0.rx3`.

### Oczy i tekstura common

Oba LOD-y oczu mają wyłącznie grupę Head z wagą 1. Skala UV oczu wynosi 1,66667 dla FIFA 14 i 15 oraz 0,75 dla FIFA 16. Dla innych układów wybierz rocznik ręcznie. Skalujemy UVChannel0 wokół (0,5, 0,5). Istniejący drugi kanał zachowujemy, brakujący kopiujemy z przeskalowanego pierwszego. Dopasowanie tekstury common wymaga sprawdzenia w grze.

### Wspólne przesunięcie XYZ

Pole **Model XYZ offset** przesuwa głowę, oczy, włosy i haircap wraz ze wszystkimi LOD-ami o ten sam wektor w osiach Blendera. Domyślnie (0, 0, 0) zachowuje wynik automatycznej korekty. Przesunięcie jest nakładane na geometrię po transferze wag i utworzeniu LOD-ów. Szkielet FC 26 pozostaje na miejscu. W CLI dopisz np. `--offset 0 -0.01 0.002`.

### Głowa i włosy

Konwerter zakłada tę samą liczbę wierzchołków głowy i zgodne pary nakładających się UV. Dla każdej pary porównuje zbiory UV sąsiadów, rozsuwa punkty w projekcji o ±0,00001 i wymaga jednoznacznego przypisania najbliższych wierzchołków bez powtórzeń. Tymczasowe kopie z Shape Keys są usuwane. Pierwotne UV głowy pozostają bez zmian. Druga warstwa to kopia pierwszej, jeśli RX3 zawiera tylko jedną. Włosy i haircap zachowują oba kanały. Dodatek tworzy dla nich VColor1 (Face Corner, Byte Color) z domyślnymi wartościami Blendera.

## Transfer wag włosów i haircapu

W oknie eksportu wybierz **Hair & Haircap Weights**. Z linii poleceń można dopisać identyfikator trybu po katalogu wyjściowym, również w check_conversion.py.

| Opcja | Argument | Działanie |
| --- | --- | --- |
| Nearest Vertex | `NEAREST` | Kopiuje wagi najbliższego wierzchołka głowy (domyślnie) |
| Nearest Edge Interpolated | `EDGEINTERP_NEAREST` | Interpoluje wagi na najbliższej krawędzi |
| Nearest Face Interpolated | `POLYINTERP_NEAREST` | Interpoluje wagi na powierzchni najbliższej ściany |

Transfer wag głowy pozostaje 1:1 w przestrzeni UV. Sprawdzono ponowny import FBX w Blenderze na modelach Fabiańskiego. Zachowanie szyi, drugiej mapy UV włosów i animacji w grze wymaga weryfikacji. FC 27 pozostaje poza zakresem tej wersji.

## Testy i wersje

Do lokalnych testów użyj Pythona 3.13 w osobnym środowisku z `python -m pip install bpy==5.2.5` lub `bpy==5.3.1`. Sprawdź interpolację przez `python test_hair.py`. Sam dodatek nie wymaga instalacji tych pakietów.

Test w osobnym procesie Pythona z bpy: `python check_conversion.py /ścieżka/FABIAŃSKI /nowy/katalog`. Weryfikuje pliki po ponownym imporcie FBX. Nie obejmuje importu do gry.

### Archiwalne paczki

- [v0.1](https://github.com/Chlipi667/rx3-frostbite-face-converter/raw/v0.1/RX3_Face_Importer.zip) — Importer z wagami i kolorami (rekonstrukcja)
- [v0.2](https://github.com/Chlipi667/rx3-frostbite-face-converter/raw/v0.2/RX3_Face_Importer.zip) — Legacy, geometria i UV (rekonstrukcja)
- [v0.3](https://github.com/Chlipi667/rx3-frostbite-face-converter/raw/v0.3/RX3_Face_Importer.zip) — Konwersja do FC 26

- [v0.4](https://github.com/Chlipi667/rx3-frostbite-face-converter/raw/v0.4/RX3_Face_Importer.zip) — wybór transferu wag włosów

Test aktualizacji dodatku w osobnym procesie Pythona z bpy: `python check_upgrade.py poprzednia_wersja.zip RX3_Face_Importer.zip`.

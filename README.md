# RX3 Face Importer 0.2

Prototyp do Blendera 5.2 i 5.3. Wybierz **Edit → Preferences → Add-ons → menu w prawym górnym rogu → Install from Disk**, wskaż RX3_Face_Importer.zip i włącz dodatek. W trybie Object Mode użyj **File → Import → FIFA Face / Hair (.rx3)**. Zaznacz jeden lub kilka modeli z tego samego katalogu. Pomiń pliki tekstur. Domyślnie indeksy są listą trójkątów. Włącz Triangle strip wyłącznie dla modeli zapisanych w tym układzie.

Każda część trafia do osobnego obiektu z numerem od zera. Importer zachowuje kolejność części bez zgadywania, która jest haircapem. Pozycje przelicza na (x, -z, y)/100, UV na (u, 1-v). Import legacy zachowuje tylko geometrię i warstwy UV. Wagi, kolory oraz szkielet będą pochodzić z docelowego modelu FC 26.

Zakres eksperymentalny obejmuje nieskompresowane pliki RX3l z jednym strumieniem na część i odpowiadającymi sobie sekcjami opisu, wierzchołków i indeksów. Brak obsługi chunkzip i RX3b. Format opracowano na podstawie analizy fifa3D_main.py i fifa3D_functions.py z FIFA 3D Importer/Exporter 0.70.0a (Death GOD 7, arti-10). Implementacja niezależna od FIFA Tools i .NET.

Testy na danych syntetycznych wymagają Pythona 3.13 z bpy 5.2.5 lub 5.3.1. Uruchom z katalogu repozytorium polecenie `python -B test_rx3.py`. Komunikat o błędnym indeksie jest częścią testu wycofania importu. Test integracyjny uruchom przez `python check_fabianski.py "ścieżka/FABIAŃSKI"` po rozpakowaniu archiwum. Potrzebne są podfoldery 14, 15, 16 i 26. Dane referencyjne nie wchodzą w skład dodatku.
Wersja 0.2 odtworzona z historii rozmowy.

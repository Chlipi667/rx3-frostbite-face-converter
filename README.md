# RX3 Face Importer 0.1

Prototyp do Blendera 5.2 i 5.3. Wybierz **Edit → Preferences → Add-ons → menu w prawym górnym rogu → Install from Disk**, wskaż RX3_Face_Importer.zip i włącz dodatek. W trybie Object Mode użyj **File → Import → FIFA Face / Hair (.rx3)**. Zaznacz jeden lub kilka modeli z tego samego katalogu. Pomiń pliki tekstur. Domyślnie indeksy są listą trójkątów. Włącz Triangle strip wyłącznie dla modeli zapisanych w tym układzie.

Każda część trafia do osobnego obiektu z numerem od zera. Importer zachowuje kolejność części bez zgadywania, która jest haircapem. Pozycje przelicza na (x, -z, y)/100, UV na (u, 1-v). Wagi trafiają do grup bone_N, a kanały 3s10n do atrybutów kolorów.

Zakres eksperymentalny obejmuje nieskompresowane pliki RX3l z jednym strumieniem na część i odpowiadającymi sobie sekcjami opisu, wierzchołków i indeksów. Brak obsługi chunkzip i RX3b. Format opracowano na podstawie analizy fifa3D_main.py i fifa3D_functions.py z FIFA 3D Importer/Exporter 0.70.0a (Death GOD 7, arti-10). Implementacja niezależna od FIFA Tools i .NET.

Wersja 0.1 odtworzona z historii rozmowy.

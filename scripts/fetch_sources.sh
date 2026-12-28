#!/bin/sh
# Download the scanned manuals and listings this emulator is built from.
# They are Computer History Museum scans, so they are fetched rather than
# committed.  See https://softwarepreservation.computerhistory.org/Rice_Computer_Project/
set -eu
cd "$(dirname "$0")/.."
mkdir -p sources
B=https://archive.computerhistory.org/resources/access/text/2015/09
fetch() { [ -s "sources/$2" ] || curl -fsSL -o "sources/$2" "$1"; }
fetch "$B/102726213-05-01-acc.pdf" 102726213.pdf            # Basic Machine Operation, 1962
fetch "$B/102726215-05-04-acc.pdf" 102726215-05-04.pdf      # Assembly Language, 1966
fetch "$B/102726215-05-06-acc.pdf" 102726215-05-06.pdf      # SPIREL, 1968
fetch "$B/102726214-05-01-acc.pdf" 102726214.pdf            # SPIREL and assembly, 1964
fetch "$B/102726208-05-01-acc.pdf" 102726208.pdf            # Operating notes (test programs)
fetch "$B/102726210-05-07-acc.pdf" 102726210-05-07.pdf      # Programming memo 6
fetch "$B/102726212-05-01-acc.pdf" 102726212.pdf            # Notes on the Genie compiler, 1964
fetch "$B/102726215-05-05-acc.pdf" 102726215-05-05.pdf      # GENIE, 1967
fetch "$B/102726215-05-07-acc.pdf" 102726215-05-07.pdf      # Library, 1967
fetch "$B/102726217-05-01-acc.pdf" 102726217.pdf            # Iliffe, Genie, 1961
fetch "$B/102726230-05-01-acc.pdf" 102726230.pdf            # Math subroutine listings
fetch "$B/102726235-05-01-acc.pdf" 102726235.pdf            # I/O library listings
fetch "$B/102726215-05-08-acc.pdf" 102726215-05-08.pdf      # Magnetic tape, 1967
fetch "$B/102726236-05-01-acc.pdf" 102726236.pdf            # Magnetic tape system listings, 1966-68
fetch "$B/102726204-05-01-acc.pdf" 102726204.pdf            # Project final technical report, 1970
fetch "https://softwarepreservation.computerhistory.org/Rice_Computer_Project/Iliffe_John/Rice%20Technical%20Guide.v2.pdf" techguide.pdf
for f in sources/*.pdf; do pdftotext -layout "$f" "${f%.pdf}.txt" 2>/dev/null || true; done
echo "sources/ ready"

*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# Texture ledger

*Every texture in the game that came from outside the project: what it is, where it was found, under what licence, when it was fetched and what was done to it. Kept so that if anyone says a texture was taken from them, there is an answer with a link, a date and a checksum.*

**The rule:** nothing from outside goes into `Assets` without a row here first. A row needs the source's address, the licence and where the licence is stated (quote the wording), the date, and the SHA-256 of the file as downloaded. The downloaded archives themselves are not in git (they can be fetched again from the address and checked against the checksum). A download needs the user's yes first. Prefer CC0 (no attribution needed); anything else needs its terms written here and in the credits file.

## How to add a row
1. Fetch the file into a scratch folder (not `Assets`). Note the page address.
2. Read the licence on that page and copy its exact wording.
3. Compute the checksum: `python -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" <file>` and the size in bytes.
4. Add the row below (and a one-line "made into the game's files by" note when a script resized or packed it).
5. Only then copy the result into `Assets`, and add it to the credits.

## 1. Downloaded textures

### <Source name> (<what it is used for>)

- **Who:** the site and the author.
- **Licence:** name, and where it is stated (address), read on `YYYY-MM-DD`.
- **Fetched:** `YYYY-MM-DD`, by hand or by the script that fetches it again and checks the checksum.
- **Made into the game's files by:** the script or the steps (resize, pack maps).

| Source page | Licence and wording | Date fetched | Downloaded file | Bytes | SHA-256 of the download | Game files | Where used |
|---|---|---|---|---|---|---|---|
| | | | | | | | |

# obezlichka — document anonymizer

## What it is

`obezlichka` is a program for Windows.
It replaces personal data in court documents with tags: `[ФИО_1]`, `[ОРГАНИЗАЦИЯ_2]`, `[АДРЕС_3]`.

- Article and instructions: https://gal001.github.io/obezlichka/
- Code mirror: https://sourcecraft.dev/karame1ka01/obezlichka
- License: MIT. Author: nib.

## Download (Windows)

1. Ready `.exe` file — one link:
   https://github.com/gal001/obezlichka/releases/latest/download/obezlichka.exe
   The `.exe` gives the same result. You do not install Python. You do not need internet.
2. Archive with the script:
   https://github.com/gal001/obezlichka/releases/latest/download/obezlichka.zip
   Unpack it into an empty folder and run `start.bat`.

Do not use `Code → Download ZIP`: that link gives source code, not the program.
You need Windows 8.1 or newer.

## Quick start

1. Download `obezlichka.exe` or `obezlichka.zip`.
2. If you use the archive, unpack it and run `start.bat`.
3. The first run creates the folder `ОБЕЗЛИЧКА` on your desktop.
4. Put your documents in `ОБЕЗЛИЧКА\INPUT`.
5. Ready files appear in `ОБЕЗЛИЧКА\OUTPUT`.
6. Answer `y` or `n` to the questions in the window.

The first run of the archive needs internet:
- it installs Python 3.12 if Python is missing;
- it creates the environment in `%LOCALAPPDATA%\ОБЕЗЛИЧКА\venv`;
- for old `.doc` files it installs LibreOffice Writer if MS Word is missing.

## Input and output

Input files: `.docx`, `.doc`, `.txt`, `.pdf`.
A `.pdf` file becomes a `.txt` file with the mark `--- стр. N ---`.
Paragraphs are separated by an empty line. Lines break after 100 characters.

## What is replaced

- Full name, address, organization.
- Phone, e-mail, SNILS, INN, passport, car number, OGRN, OGRNIP.
- Cadastral number → `[КАДАСТР_***123]`. The last 3 digits stay.
- Long numbers (account, decision) → `[НОМЕР_***123]`.
- Case number (`дело № 2-1234/2026`, `№ А32-12345/2025`) → `[ДЕЛО_1]`. The same case gets the same tag.
- Birth date → `[РОЖДЕНИЕ_***80]`. The last 2 digits of the year stay. Document dates do not change.

## What is NOT replaced

- Settlements, villages, cities, districts, regions.
- Government bodies: Government, Ministry, Administration, courts.
- Codes and short forms: ГК РФ, ГПК РФ, ВС РФ, КС РФ, Президиум, Пленум, РСФСР, СССР, ЕГРН, ЕГРП.
- The settlement name in a phrase stays as text: «Администрация муниципального образования [ОРГАНИЗАЦИЯ_1] сельское поселение».

## Exceptions file

`exceptions.txt` lists words and phrases that you do not anonymize.
Write one item on each line. Lines with `#` are comments.
Add an item if the program hid a word by mistake. Then save the file and start the program again.

- An item of 3 characters or less (`РФ`, `ФЗ`, `ООО`, `РА`) must match a whole word.
- An item of 4 characters or more (`Сбер`, `Майкоп`) matches inside a word, so `Майкоп` also hides `Майкопский`.
- Case does not matter.

## Before → after example

Before:
> Мировой судья судебного участка № 12 г. Майкопа рассмотрел дело № 2-123/2026
> по иску Иванова Ивана Ивановича, 12.03.1980 года рождения, СНИЛС 123-456-789 00,
> к ООО «Ромашка», тел. +7 900 123-45-67, e-mail: ivanov@example.ru.
> Адрес истца: ул. Восточная, дом №9, кв. 1, г. Майкоп.
> ИНН 0102003034, ОГРН 1020100000000.

After:
> Мировой судья судебного участка № 12 г. Майкопа рассмотрел дело № [ДЕЛО_1]
> по иску [ФИО_1], [РОЖДЕНИЕ_***80], СНИЛС [СНИЛС_1],
> к [ОРГАНИЗАЦИЯ_1], тел. [ТЕЛЕФОН_1], e-mail: [EMAIL_1].
> Адрес истца: [АДРЕС_1], г. Майкоп.
> ИНН [ИНН_1], ОГРН [ОГРН_***000].

## License (MIT)

License: MIT. See the file `LICENSE`. The program is given "as is", without any warranty.
The author does not have to answer questions, reports or suggestions.

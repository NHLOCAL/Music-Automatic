# Windows Releases

מסמך זה מתאר את תהליך ה-`CI/CD` הנוכחי לפריסת אפליקציית ה-`Windows` של `Album Deduplicator`.

## קבצים רלוונטיים

- `frontend/package.json`
- `frontend/electron/app-version.cjs`
- `frontend/electron-builder.config.cjs`
- `frontend/scripts/sync-icons.py`
- `.github/workflows/album-deduplicator-windows-release.yml`

## מה ה-workflow עושה

1. `verify` רץ ב־Windows בבקשות מיזוג ובדחיפות ל־main שנוגעות ליישום, למודל או לתהליך ההפצה, וכן בהפעלה ידנית ובדחיפת תג גרסה. הוא מריץ בדיקות שרת וממשק, בונה מתקין אחד ומפעיל את בדיקות ההתקנה. רק לאחר הצלחה נשמרים המתקין, קובץ ה־blockmap וקובץ `latest.yml` בתוצר `windows-x64`.
2. `publish-release` רץ רק בדחיפת תג גרסה ולאחר הצלחת `verify`. הוא מוריד את התוצר מאותה ריצה, מאמת את SHA-512 מול `latest.yml` ומפרסם את שלושת הקבצים באמצעות GitHub CLI. הרשאת כתיבה ניתנת רק לשלב זה.

## איך משחררים גרסה

1. ודא שהבדיקות עוברות מקומית:

```bash
cd album_deduplicator
python -m pip install -r requirements-build.txt
pytest tests -q

cd frontend
npm ci
npm test
npm run dist:desktop
python ../scripts/verify_desktop_bundle.py --installer-dir desktop-dist
```

2. החלף את X.Y.Z במספר גרסה חדש וצור תג:

```bash
git tag album-deduplicator-vX.Y.Z
git push origin album-deduplicator-vX.Y.Z
```

3. ה-workflow ייצור `GitHub Release` ויצרף אליו את מתקין ה-`Windows`

במהלך ה-build:

- `frontend/electron/app-version.cjs` מעדיף את `GITHUB_REF_NAME` או tag מקומי שמצביע ל-`HEAD`
- `electron-builder` מקבל את הגרסה דרך `extraMetadata.version`
- `Electron` מעביר את אותה גרסה גם ל-backend דרך `ALBUM_DEDUP_VERSION`

## למה נבחרה הגישה הזו

- `electron-builder` כבר נמצא בפרויקט ומוגדר ל-`NSIS`, כך שאין צורך להוסיף מערכת packaging נוספת
- ה-tag ב-Git הוא כעת מקור האמת לגרסת release, ולכן לא צריך לעדכן ידנית את `frontend/package.json` לפני כל שחרור
- האייקון של האפליקציה נגזר אוטומטית מתוך `album_deduplicator/frontend/build/icons/app-icon-source.png`, כך שחלון ה-`Electron`, קובץ ה-`exe`, המתקין וה-uninstaller משתמשים באותו נכס רשמי
- `GitHub Releases` הוא provider נתמך ישירות על ידי `electron-builder`, ולכן התהליך קצר ויציב יותר מפתרון custom
- הפלט כולל `latest.yml`, כך שאם בהמשך תתווסף שכבת `electron-updater`, בסיס הפרסום כבר קיים
- ה-workflow מפריד בין `preview artifacts` לבין release אמיתי, כדי לא לפרסם כל build ללקוחות
- תוצרי ה-desktop נכתבים ל-`frontend/desktop-dist` ולא ל-`frontend/dist`, כדי למנוע רקורסיה מול משאבי ה-renderer שנארזים יחד עם האפליקציה

## מגבלות נוכחיות

- ה-release כרגע לא מבצע `code signing`
  - ב-`Windows`, אפליקציה לא חתומה עלולה לקבל אזהרות `SmartScreen`
  - ה-workflow מבטל `CSC_IDENTITY_AUTO_DISCOVERY` כדי למנוע כשלי build בסביבה לא חתומה

## תחזוקת אייקון האפליקציה

- מקור האמת של האייקון הוא `album_deduplicator/frontend/build/icons/app-icon-source.png`
- `npm run sync:icons` יוצר/מעדכן ממנו את:
  - `frontend/build/icons/app-icon.ico`
  - `frontend/public/app-icon.png`
  - `frontend/electron/assets/icons/app-icon.png`
  - `frontend/electron/assets/icons/app-icon.ico`
- `npm run build`, `npm run electron`, ו-`npm run dev:electron` מריצים את הסנכרון הזה אוטומטית, כך שכל build או הרצה של מעטפת ה-Desktop משתמשים בגרסה המעודכנת של האייקון

## שרת עצמאי ובדיקת התקנה

`requirements-build.txt` מגדיר את PyInstaller ואת גרסאות ספריות החישוב. יש להתקין אותו בסביבת Python 3.12 מבודדת לפני בניית המתקין. `npm run dist:desktop` מקפיא את השרת אל `build/backend/album-deduplicator-api` ואורז אותו במשאבי Electron. כל רכיבי LightGBM ו-scikit-learn, המודל מתוך `similarity_model/models` והנחיות Gemini נכללים בחבילה. לפי [תיעוד PyInstaller](https://pyinstaller.org/en/stable/runtime-information.html), נתיבי המשאבים נקבעים יחסית למודולים הארוזים

השרת הארוז מקבל פורט מ-Electron ובדיקת ההתקנה נכשלת אם המודל אינו נטען. מטמון ולוגים נשמרים תחת `%LOCALAPPDATA%/Music Automatic/Album Deduplicator`, ומשאבי המודל נשארים בתיקיית ההתקנה

לפני פרסום, ה-workflow מריץ את מתקין NSIS במיקום ברירת המחדל למשתמש ובודק את השרת המותקן עם PATH שמכיל רק את System32, ללא משתני Python. הבדיקה מאמתת health, חוזה API, סריקת שני אלבומים, hash זהה של המודל ו-32 תחזיות זהות להרצה מהמקור. היא פותחת גם את Electron המותקן ומאמתת שקובצי React והממשק נטענים ושגשר preload מחובר לשרת ולגרסה הנכונים, ואז מסירה את התקנת הבדיקה. זו בדיקת ריצה מבודדת במחשב Windows, ולא בדיקת VM ללא Python מותקן

```bash
python ../scripts/verify_desktop_bundle.py --installer-dir desktop-dist
```

חתימת קוד היא שיפור עתידי לתהליך הפרסום

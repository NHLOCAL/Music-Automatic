# Music Automatic

כלים לאיתור אלבומים כפולים, להשוואת איכות בין עותקים ולארגון ספריית מוזיקה.

## איתור כפילויות ב־Windows

[הורדת הגרסה האחרונה](https://github.com/NHLOCAL/Music-Automatic/releases/latest) · [התקנה והפעלה](album_deduplicator/README.md)

בחרו את התיקיות לסריקה, השוו בין הרצועות והעטיפות ובחרו איזה עותק לשמור. אפשר להאזין לשירים לפני שמאשרים את העברת העותקים המיותרים לסל המחזור.

היישום משתמש בשרת Python מקומי. מודל הדמיון כבר מאומן, והשימוש ב־Gemini הוא אופציונלי.

## הפרויקטים במאגר

| פרויקט ומדריך | מה אפשר לעשות בו |
| --- | --- |
| [Album Deduplicator](album_deduplicator/README.md) | לאתר ולהשוות אלבומים דרך יישום Windows, שורת הפקודה או API מקומי. |
| [Music Organizer](music_organizer/README.md) | לתקן קידוד עברי בתגיות MP3, לשנות שמות רצועות ולמזג תיקיות אמנים. הכלים בפיתוח ומומלץ לגבות את הקבצים לפני השימוש. |
| [Similarity Model](similarity_model/README.md) | להכין נתוני אימון, לאמן את מודל LightGBM ולבדוק את דיוק החיזוי. |

[בדיקות ביצועים ותאימות](tools/README.md) · [דיווח על תקלה](https://github.com/NHLOCAL/Music-Automatic/issues) · [רישיון MIT](LICENSE)

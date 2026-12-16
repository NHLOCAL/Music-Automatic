from difflib import SequenceMatcher
from rapidfuzz import fuzz, process
# יבוא פונקציה לקריאת עץ תיקיות
from os.path import join, getsize

def find_text_similarity(text, text_list):
    """
בדיקת דמיון בין מחרוזת מסויימת לרשימת מחרוזות
    
פרמטרים:
    פרמטר 1 = מחרוזת טקסט
    פרמטר 2 = רשימת מחרוזות טקסט

תוצאה:
    טאפל עם 3 משתנים:
    אייטם 1 - שם השיר הדומה ביותר
    אייטם 2 - מספר המייצג את רמת הדמיון
    אייטם 3 - כרגע מחזיר "None"
    """
    if not text_list:
        raise ValueError("max() arg is an empty sequence")
    best = None
    best_score = -1.0
    for item in text_list:
        if item == text:
            continue
        matcher = SequenceMatcher(None, text, item)
        if matcher.real_quick_ratio() <= best_score or matcher.quick_ratio() <= best_score:
            continue
        score = matcher.ratio()
        if score > best_score:
            best, best_score = item, score
    if best is None:
        raise IndexError("list index out of range")
    return best, best_score, None


# הפונקציה מקבלת ערכי מספרים מפונקציית "find_text_similarity"
# הפונקציה מחזירה אמת אם המחרוזות מתאימות
def similarity_sure(text, text_list, Similarity_sure=True):
    """
מחשב את רמת ההתאמה בין מחרוזות, ומחזיר אמת או שקר
בהתאם לאורך המחרוזת לחיפוש
הפונקציה מחזירה אמת רק אם רמת ההתאמה גבוהה מאוד

פרמטרים:
    פרמטר 1 = מחרוזת טקסט
    פרמטר 2 = רשימת מחרוזות טקסט
    פרמטר 3 = אופציונלי - הגדרת התאמה גבוהה או בינונית.
ניתן להכניס אמת או שקר. ברירת המחדל היא אמת.
    
תוצאה:
    "True" + שם המחרוזת הדומה ביותר' או "False" + "None"
    """
    # ניתוח ערכי המשתנים בהתאם לאורך המחרוזת
    str_len = len(text.replace(" ", ""))

    # הגדרת רמת ההתאמה הנדרשת בתרגיל חשבוני בהתאם לפרמטר שהוכנס לפונקציה
    if Similarity_sure == False:
        Required_level_similarity = 1.0 - (str_len * 0.02)
    elif Similarity_sure == True:
        Required_level_similarity = 1.0 - (str_len * 0.01)
    
    if not text_list or all(item == text for item in text_list):
        # Preserve the original exceptions when no non-identical choice exists.
        return find_text_similarity(text, text_list)

    # SequenceMatcher's matching blocks form a common subsequence. The
    # longest common subsequence (Indel ratio) therefore bounds its score.
    # Leave a percentage point of slack at floating-point boundaries.
    cutoff = max(0, int(Required_level_similarity * 100) - 1)
    best = None
    best_score = -1.0
    for item, _, _index in process.extract_iter(text, text_list, scorer=fuzz.ratio, score_cutoff=cutoff):
        if item == text:
            continue
        score = SequenceMatcher(None, text, item).ratio()
        if score >= Required_level_similarity and score > best_score:
            best, best_score = item, score
    return best is not None, best


def main():
    import os
    text_list = os.listdir()
    for text in text_list:
        most_similar_string, max_similarity, sum_list = find_text_similarity(text, text_list)
        print(text)
        print(f'השם הדומה ביותר למחרוזת הראשונה הוא "{most_similar_string}" עם דמיון של {max_similarity:.2f}')
        print("-" * 70)
        
        # הדפסת רשימת המחרוזות עם רמת הדמיון שלהם למחרוזת הנוכחית
    if False:
        num = 0
        for i in sum_list:
            print("{} {} {}".format(i[0], "=", i[1]))
            if num == 1:
                break
            num += 1

if __name__ == '__main__':
    main()


from difflib import SequenceMatcher
from rapidfuzz import fuzz, process


def _best_match(text, choices, threshold):
    """Use a longest-common-subsequence bound, then score exactly.

    SequenceMatcher's matching blocks form a common subsequence. Its
    score cannot exceed the normalized Indel similarity. Use a little
    slack at floating point boundaries and break exact ties by input order.
    """
    if not choices:
        raise ValueError("max() arg is an empty sequence")
    if all(item == text for item in choices):
        raise IndexError("list index out of range")

    best, best_score, best_index = None, -1.0, len(choices)
    cutoff = max(0, int(threshold * 100) - 1)
    limit = 8
    leaders = process.extract(text, choices, scorer=fuzz.ratio, score_cutoff=cutoff, limit=limit)

    def consider(item, upper_bound, index):
        nonlocal best, best_score, best_index
        if item == text or upper_bound + 1e-8 < best_score * 100:
            return
        score = SequenceMatcher(None, text, item).ratio()
        if score >= threshold and (score > best_score or (score == best_score and index < best_index)):
            best, best_score, best_index = item, score, index

    for choice in leaders:
        consider(*choice)
    # A full shortlist is only sufficient if the remaining upper bounds
    # are strictly lower. Revisit *all* potential winners and ties otherwise.
    if len(leaders) == limit and leaders[-1][1] + 1e-8 >= best_score * 100:
        seen = {index for _, _, index in leaders}
        cutoff = max(cutoff, int(best_score * 100) - 1)
        for item, bound, index in process.extract_iter(text, choices, scorer=fuzz.ratio, score_cutoff=cutoff):
            if index not in seen:
                consider(item, bound, index)
    return best, best_score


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
    best, best_score = _best_match(text, text_list, 0.0)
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

    best, _ = _best_match(text, text_list, Required_level_similarity)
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


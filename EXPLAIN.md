# EXPLAIN — Messy CSV Intake Cleaner (5 minute me samjhao)

Ye file tumhare liye hai: project ko apne words me, Hindi-English mix me,
5 minute me explain karne ke liye. Pehle script padho, phir bina dekhe
bolne ki practice karo. Interview me code ratta nahi, **flow aur decisions**
samajhna important hai.

---

## 1. Problem kya hai? (1 minute)

"Real life me CSV file kabhi clean nahi hoti. Form ya Excel se aayi file me
headers me extra spaces hote hain, email kabhi capital me, phone number har
row me alag format me, date kabhi `05/01/2026` kabhi `08 Jan 2026`, duplicate
rows, empty rows, aur kuch galat values — jaise age me `thirty` likha hai.

Agar ye file seedha database ya report me chali jaye, to errors aayenge.
Mera tool is messy CSV ko leta hai, clean karta hai, duplicates hatata hai,
aur ek **validation report** deta hai ki kya-kya galat tha. Sirf Python
standard library use ki hai — koi install nahi chahiye."

**Demo line:** "Sample file me 12 rows thi. Output me 9 clean rows aayi —
1 empty row gayi, 1 exact duplicate gaya, 1 duplicate email gaya, aur
5 rows me total 8 issues mile, sab report me line number ke saath."

## 2. Kaise kaam karta hai? Flow (2 minute)

Code ek hi file me hai — `cleaner.py`. Flow 5 steps me hai:

1. **Header normalise** — ` Email Address ` → `email`, `Phone Number` →
   `phone`, `Amount (INR)` → `amount_inr`. Lowercase, special characters
   ki jagah underscore, aur known naam (aliases) ek standard naam pe map.
   Agar do headers same ho jayein to dusre ko `_2` suffix milta hai.
2. **Har row clean** — column ke naam se decide hota hai ki rule kya lagega:
   - `email` → lowercase + format check (`rahul-at-example.com` invalid)
   - `phone` → spaces/dash/brackets hatao, sirf digits aur starting `+`
     rakho, 7–15 digits hone chahiye
   - `age` → number hona chahiye, 0–120 ke beech (`150` aur `thirty` invalid)
   - `*_date` → kai formats try karke ISO `YYYY-MM-DD` me badlo
   - `amount`/`price` → `₹1,200.50` → `1200.50`, negative invalid
   - `name`/`city` → extra spaces hatao, Title Case karo
3. **Invalid value blank + report** — galat value ko chup-chaap aage nahi
   bhejte. Output me wo cell empty hota hai, aur report me line number,
   field, original value aur issue type likha jata hai. **Data gayab nahi
   hota, traceable rehta hai** — ye sabse important design decision hai.
4. **Dedupe (2 level)** — pehle exact duplicates (cleaning ke *baad* same
   hone wali rows), phir optional key dedupe: `--dedupe-key email` doge to
   same email wali dusri row hat jayegi, pehli wali rahegi. Empty email wali
   rows ko ek dusre ka duplicate **nahi** maante — warna saari bina-email
   wali rows ud jayengi.
5. **Output** — `cleaned.csv` + `report.json` (counts, issues by type,
   missing per column, examples) + terminal pe chhoti summary.

## 3. Demo kaise dikhayein? (1 minute)

```bash
python3 cleaner.py sample_messy.csv --out cleaned.csv --report report.json --dedupe-key email
python3 -m unittest discover -s tests -v
```

Pehle `sample_messy.csv` dikhao (mess), phir command chalao, phir
`cleaned.csv` aur `report.json` kholo. Last me tests chalao — **11 tests,
sab pass**. Ye dikhata hai ki code sirf chalta nahi, verified bhi hai.

## 4. Interview questions — ready answers (1 minute + Q&A)

**Q1. Pandas kyun nahi use kiya?**
"Chhoti intake file ke liye stdlib ka `csv` module kaafi hai. Koi dependency
nahi, kahin bhi chalega. Pandas tab use karunga jab analysis ya badi file
pe heavy transformation chahiye ho."

**Q2. Duplicate kaise pakadte ho?**
"Cleaned row ko tuple bana ke ek `set` me rakhta hun — set lookup O(1) hai,
to har row ek baar check hoti hai. Key dedupe me sirf email (ya jo column
diya) ka tuple set me jata hai. Pehli row hamesha rehti hai."

**Q3. Galat data ka kya karte ho — delete kar dete ho?**
"Row delete nahi hoti, sirf galat cell blank hota hai, aur report me line
number ke saath entry jaati hai. Client ko pata chalta hai ki kya fix karna
hai. Silent delete dangerous hota hai."

**Q4. Date `01/05/2026` ka matlab 1 May hai ya 5 January?**
"Ye genuine ambiguity hai. Mera code day-first (`DD/MM/YYYY`) assume karta
hai kyunki India me yahi common hai. Real client ke liye main format ko ek
setting bana dunga taaki source ke hisaab se choose ho."

**Q5. Badi file (1 lakh+ rows) aayi to?**
"Abhi rows memory me rakhta hun — intake size ke liye theek hai. Badi file
ke liye output ko streaming me likhunga (row-by-row write), dedupe set
phir bhi chalega kyunki sirf keys store hote hain."

**Q6. Email validation kitna strong hai?**
"Regex se sirf format check hai — `@` aur domain me dot. Ye guarantee nahi
ki email exist karta hai; uske liye confirmation mail ya verification
service lagegi. Main ye limitation README me saaf likhta hun."

**Q7. Tests me kya cover hai?**
"11 tests: har field helper alag se (email, phone, age, date, amount,
header), phir end-to-end — puri file clean karke output rows aur report
counts check, email dedupe, aur error cases jaise empty file ya galat
dedupe key. `unittest` use kiya, koi install nahi."

**Q8. Excel se aayi CSV me kuch special hota hai?**
"Haan, Excel aksar file ke start me BOM character jod deta hai, jisse pehla
header kharab ho jata hai. Isliye file `utf-8-sig` encoding se kholta hun —
BOM automatically handle ho jata hai."

**Q9. Naya column type add karna ho to?**
"`field_kind()` function column naam se type decide karta hai, aur har type
ka chhota sa cleaner function hai jo sahi value ya `None` deta hai. Naya
type matlab ek naya function aur ek line mapping — baaki flow same."

**Q10. Is project me sabse mushkil / interesting part kya tha?**
"Dedupe ke edge cases: cleaning se *pehle* alag dikhne wali rows cleaning
ke *baad* duplicate ho sakti hain, isliye dedupe cleaned values pe hota
hai. Aur empty email wali rows ko duplicate na manna — ye chhota decision
bada data loss rokta hai."

## 5. Ek line me band karo

"Ye ek chhota but complete intake tool hai: messy CSV in, clean CSV +
validation report out, duplicates handled, har galti traceable, zero
dependencies, 11 tests ke saath."

---

### Yaad rakhne wale numbers (sample run se, real hain)

- Input: **12 rows** → Output: **9 rows**
- Removed: 1 empty + 1 exact duplicate + 1 duplicate email
- Issues: **8 total, 5 rows me** — invalid_age 2, missing_value 2,
  invalid_email / phone / date / amount 1-1
- Tests: **11, sab pass** (`python3 -m unittest discover -s tests -v`)

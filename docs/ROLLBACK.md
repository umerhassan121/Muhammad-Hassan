# Rollback

1. Pehle backup lein.
2. Purana folder delete na karein; wahi wapas jane ka raasta hai.
3. Is step mein code, database aur migrations nahi badle. Sirf nayi files judi hain:
   tools/make_release_zip.py, tests/test_release_zip.py, .dockerignore, .env.example,
   README.md, PROGRESS.md, MANIFEST.txt, docs/ROLLBACK.md, docs/DEPENDENCIES.md.
   Inhein hata dein to pehle jaisa ho jata hai.

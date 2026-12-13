"""🎬 Sekans filmi (PLAN_FILM v2, adım 2–8): Seedance 2.5 ile TEK üretimde 4–30 sn'lik çok çekimli parçalar.

Akış: senaryo (30 sn'lik parçalar, numaralı çekimler) → anahtar kareler (hikaye.py, kendini denetleyen) →
Seedance 2.5 reference-to-video (karakter/eşya/mekân/stil sayfaları + devam videosu + ses örnekleri) → Türkçe ses:
  (a) Seedance kendi sesi, ses örnekleri yalnız tını referansı;
  (b) model sessiz; ElevenLabs replik + konuşma çekimine Kling LipSync + ElevenLabs ortam sesi →
birleştir (rötuş, flashback, müzik kısma) → kalite kontrol (kareler + whisper transkripti) → kelime kelime altyazı.
Ücretli adımlar teklif → onay ile; geliştirme FABRIKA_SAHTE=1."""
import copy
import json
import re
import shutil
import subprocess
import threading
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException

import fal_katman as fk
import sunucu as S

router = APIRouter()

# ---------------- Seedance uçları (adım 0 katalog bilgisi) ----------------
SEEDANCE = {
    "hizli": {"endpoint": "bytedance/seedance-2.5/flash/reference-to-video", "resolution": "480p", "ad": "Hızlı taslak (480p)"},
    "dengeli": {"endpoint": "bytedance/seedance-2.5/flash/reference-to-video", "resolution": "720p", "ad": "Dengeli (720p)"},
    "eniyi": {"endpoint": "bytedance/seedance-2.5/us/reference-to-video", "resolution": "1080p", "ad": "En iyi (1080p)"},
    "taslak": {"endpoint": "bytedance/seedance-2.5/us/reference-to-video", "resolution": "480p", "draft": True,
               "ad": "Yükseltilebilir taslak (480p → sonra 1080p)"},
}
TASLAK_TAMAMLA = "bytedance/seedance-2.5/us/draft/complete"
DUDAK_EP = "fal-ai/kling-video/lipsync/audio-to-video"
KUYRUK_SN = 5.0          # devam videosu: önceki parçanın son 5 sn'si
TTS_MODEL = "eleven_v3"

# ---------------- Adım 4: kusur / gerçekçilik ----------------
CTLT = ("LOOK (camera, tone, light, texture): shot on a real handheld cinema camera with a natural lens, slight organic "
        "camera sway, real motion blur on fast moves, occasional focus breathing and small exposure shifts when the light "
        "changes; natural film tone with soft, lifted blacks and gently warm skin; light comes ONLY from physical "
        "sources in the scene (sun, windows, lamps, screens) and behaves physically; real textures — skin pores, fine "
        "hairs, fabric creases, dust, scuffs, fingerprints, worn edges. Objects have weight: impacts cause a jolt, a "
        "reaction, and an aftermath (things settle, dust drifts, people catch their breath).")
INSAN_KAMERASI = ["handheld follow", "slow push-in", "crash zoom", "whip pan", "walking backwards in front of the subject",
                  "over-the-shoulder", "static tripod wide", "low angle", "foreground blocking (something passes close "
                  "to the lens and briefly covers the frame)", "rack focus", "tracking side-on"]
YASAK = re.compile(r"\b(perfect(ly)?|flawless|8k|4k|ultra[- ]?(hd|realistic|detailed)|masterpiece|best quality|hyper[- ]?realistic|"
                   r"award[- ]winning|trending on artstation|octane render|unreal engine)\b,?\s*", re.I)
NEGATIF = ("AVOID: a second copy of any character; extra people who are not listed; headless or faceless bodies (the "
           "character sheets have neck-down panels — never show a body without a head); merged or deformed hands and "
           "fingers; subtitles, captions, logos or any on-screen text; a frozen, perfectly static camera; plastic, "
           "airbrushed skin; background music.")
MAGI_NEGATIF = ("AVOID: background music; extra people who are not listed; a second copy of any character; headless or "
                "faceless bodies; merged or deformed hands; subtitles, captions or on-screen text.")
RENK_ROTUS = ("colorbalance=rs=0.025:bs=-0.02:rm=0.015:bm=-0.015,eq=contrast=0.97:saturation=0.94:gamma=1.02,"
              "curves=all='0/0.035 0.5/0.5 1/0.97',noise=alls=4:allf=t")


def temizle(metin):
    """'perfect / 8k / masterpiece' gibi plastik görüntü getiren kelimeleri atar."""
    return re.sub(r"[ \t]{2,}", " ", YASAK.sub("", metin or "")).strip()


# ---------------- Adım 2: senarist kuralları ----------------
# SEKANS_KURALLARI: planı yazan ve kapıda onaran model aynı kuralları okur (kapi.ONARIM_TALIMATI de kullanır).
# Kural metninde süslü parantez yok (SEKANS_TALIMATI .format() ile doldurulur).
SEKANS_KURALLARI_ESKI = """STORY RULES
- Keep EVERY concrete detail the person gave (places, landmarks, time of day, vehicles, who does what, in which order;
  lines they wrote are used word for word). Add only what is needed to make it watchable.
- Start IN THE MIDDLE of the action: the problem or the hook is visible in the first second of part 1 ("kanca").
- Every part ends on a small open question or a turn ("merak") that makes you want the next part.
- Introduce characters by letting them TALK (a line that shows who they are), not by narration.
- Pacing: fights/chases = quicker cuts (2 s shots); the emotional finale = longer, slower shots; leave a breath (a quiet
  reaction shot) between big beats.
- EVENT MAP (when a STORY BIBLE is given; checked by code): every shot has "olay" = the number of the story event it
  shows (from 1). Every event has at least one shot, events appear in order (the numbers never go back), every quoted
  line of the bible is spoken word for word in some shot. NEVER drop an event - drop decoration inside events instead.
  REQUIRED content of an event = its spoken line + every setup/payoff tied to it in SETUPS -> PAYOFFS + its main action;
  give shots to events by how much required content they hold (an event with a payoff hug AND a line needs 2 shots;
  a scene-setting event can share one wide shot). Other details may be dropped.
  The cause of each event ([why: ...]) is visible in its shot or before it.
- TIME BUDGET (hard, checked by code): every shot lasts at least 2 s (a shot with a line at least 2.5 s); a part of S
  seconds has at most floor(S / 2.5) shots: 8 s -> 3 shots, 10 s -> 4, 12 s -> 4, 15 s -> 6. So a part holds at most that
  many visible actions. If the story has more, SIMPLIFY: keep the action that carries each story event, DROP decoration
  (extra glances, small gestures, repeated reactions). Never squeeze several actions into one shot. "aksiyon" is at most
  25 words. Short story (20 s or less): prefer ONE or TWO parts with 3-4 shots each.
- Dialogue: natural everyday Turkish, short (1-10 words per line), at most one line per shot, at most 2 speakers per part,
  only one person speaks at a time. The NEXT shot or the same shot shows the listener's physical reaction ("tepki").
- A flashback/insert is allowed: mark it on the part as "flashback" with the second it starts.

CONTINUITY RULES
- Fix ONE set layout per location in "mekanlar" (what is screen-left/right/background, where the light comes from).
- "durum" is the ONE place where staging lives: who is screen-left / screen-right, facing where, posture, what is held in
  which hand, where animals/props are. "yerlesim" only repeats it in one short line and never adds or changes anything;
  the camera stays on ONE side of the action (180 degree rule). Directions only relative to the camera.
- A part that continues the previous part directly (same place, same moment) has "devam": true.
- NO OFF-CAMERA MOVES (checked by code): a person, vehicle or object that is somewhere else in a later shot must be
  SEEN moving there in a shot (the move is that shot's action and counts in its budget), otherwise it stays where it was.
  BAD: shot 1 "Selim stands beside the table", shot 6 "Selim at the cafe door" (never seen walking). BAD (2 s): "Deniz
  springs up from the desk and pulls the door open" when the door is across the room - split it ("Deniz crosses the room
  to the door" / "he pulls the door open") or put the door next to the desk in "mekanlar". Everything that enters gets an
  end: it leaves on screen (the van drives off) or its place stays written in "durum".
- PART BOUNDARY (hard, checked by code): the next part starts from the LAST FRAME of this part. So (A) the next part's
  "durum" is exactly the moment this part's last shot ends - nothing happens off camera between parts (a person who
  moves, an object that changes hands or place, must do it in a shot); (B) the LAST shot of every part except the final
  one is medium or wide (never a close-up) and shows everyone and every key object named in the next "durum", saying
  each one's final place and posture. Put a close-up one shot earlier if needed.
- "esyalar": every object that appears in 2+ parts or matters to the story, with a precise look.
- Same clothes in every part unless the story changes them.

LOGIC RULES - the video model takes every word literally and forgets everything between parts. A strict checker reads
the plan before anything is paid for and REJECTS a plan that breaks any rule below. Write it right the first time.
1. "durum" for EVERY part: the exact state of the world at its first frame - where each visible person is, their posture,
   and every prop the story has changed so far. It must carry over the END of the previous part.
   BAD (part 3, after part 2 ended with the table tipped over): "Omer and Ayla sit at the cafe table."
   GOOD: "The marble table lies on its side on the cobblestones, shattered tea glasses around it; Omer and Ayla crouch
   behind it." Something knocked down stays down; something broken stays broken; a man on the ground stays on the ground
   unless a shot shows him getting up.
2. Say only what IS in the frame. The model ignores no / not / without / empty / never / nobody / nothing and draws the
   noun anyway. BAD: "the terrace is empty, no attackers left". GOOD: "toppled chairs; Masked man A lies motionless on
   the cobblestones". An emptied bag/pouch/glass: "hangs flat and limp", "turned upside down", never "empty".
   Negative words are forbidden in every English field (durum, kare, yerlesim, aksiyon, tepki, ses,
   gorunus, tarif_en). Spoken Turkish lines may say anything.
3. No counts of people. BAD: "two masked men", "exactly three guards". GOOD: list every extra person in "oyuncular" with
   a label (etiket "Masked man A", "Masked man B") and name them in every shot. Anonymous far-background passers-by are
   the only unnamed people.
4. Every person named in a part (durum, shots, lines) is in "oyuncular", spelled exactly as its "etiket"; every person in
   "oyuncular" appears in at least one part. The speaker of a line ("replik.kim") is that same etiket and is visibly in
   the part (named in its durum or shots).
5. A weapon a person carries all along goes in his "gorunus" ("black baton in his right hand") so it exists from his
   first frame. Every weapon/prop that enters has a fate in the same shot or a later one: used, dropped (say where it lands - it stays
   there) or taken. Do not hand out guns that nobody fires; prefer bare hands, batons or knives. What a person holds in
   the shots matches his "gorunus" (gorunus says baton -> shots say baton, never knife).
6. ONE physical action per shot: the subject does ONE thing, plus at most its immediate result. Code counts the moving
   verbs of each subject (turning/looking is not counted, "-ing" words are not counted): a 2 s shot allows 1 for the
   main subject, a 2.5-4.9 s shot 2 (an action and its follow-through), 5+ s 3; something else may show the result.
   BAD (3 s): "A pigeon walks up, hops onto his palm and pecks the seed" (3 verbs for the pigeon).
   GOOD (3 s): "A pigeon, already at the boy's feet, hops onto his open palm and pecks the seed." (2 verbs)
   BAD (2 s): "Emre runs to the birds and reaches out" (2 verbs in 2 s). GOOD (2 s): "Running toward the birds, Emre
   loses the ball; it rolls into the flock." (Emre 1 verb "loses", the ball 1 verb "rolls".) In fights ONE opponent
   attacks per shot, two per part at most. BAD: "he shoots up, the chair topples, he turns to her and extends an arm"
   (three actions). GOOD: shot 1 "he shoots up from his chair and the chair topples onto the cobblestones"; shot 2 "standing
   by the table, he turns to her". More actions than the time budget allows? Drop the least important one.
   Objects in hands: an object is held only if the "durum" says it is in that hand or a shot shows it being picked up
   (BAD: "he lifts the ball" when the ball rolled away and nobody picked it up). Name left/right hand only when needed,
   and then the same hand everywhere. Inner feelings are invisible: write what the body does ("his eyes fill, he looks
   down"), never "bittersweet", "he realizes", "he feels".
7. Place + posture: the FIRST shot of every part and every close-up say where the person is and how they stand.
   BAD: "Omer smiles." GOOD: "Omer, seated at the marble table on the terrace, smiles at Ayla." Close-ups also name what
   is behind the face ("standing in the alley, the stone wall behind him").
8. A part in a NEW place describes only that place. BAD (alley part): "blue police light from the terrace behind them".
   GOOD: "blue police light flickers on the alley walls". The model teleports people back to any place it reads.
9. A shot with a line: medium or close-up (never wide), the speaker's face visible and turned to the listener (never
   "from behind" or "back to camera"), at least 2.5 s long and long enough for the words (Turkish is about 2.5 words per
   second: 8 words -> at least 3.2 s). No quote marks or emoji inside the line text.
   COVERED FACE: a person whose face is covered (balaclava, ski mask, visor down, scarf over the face) has "yuz_kapali":
   true in "oyuncular"; his line is a VOICE from behind the mask: "replik.ekranda": false, and the shot shows the
   LISTENER's face (the listener is named in the shot, medium or close-up). The same for a speaker turned away or far
   away: either change the framing so the face is seen, or set "ekranda": false - never a hidden face with ekranda true.
10. Shots cover the part from 0 to "sure" with no gaps or overlaps (next "bas" = previous "son", last "son" = sure);
   "sure" is 4-30 s.
11. Every English field is English only: Turkish letters (c-cedilla, g-breve, dotless i, o-umlaut, s-cedilla, u-umlaut)
   appear only inside spoken lines and inside people's names. No placeholders, no "None", no empty "aksiyon".
12. "gorunus" describes what the person HAS, consistently (one hair colour, one length). BAD: "no beard". GOOD:
   "clean-shaven". "gorunus" = body and clothes ONLY: never where a carried object is ("pouch in his coat pocket",
   "holding a ball") - objects live in each part's "durum". "mekanlar[].tarif_en" = the place ONLY, never a person."""

# Faz 8 — dünya defteri: süreklilik DÜZ YAZI değil VERİ (mekanlar[].noktalar/yakin, parça 1 + yeni mekânda "dunya",
# her çekimde "degisim"). "durum" kodla üretilir (film.dunya_uygula); eski (dunya'sız) planlar SEKANS_KURALLARI_ESKI ile.
_KURAL_DUNYA = """WORLD BOOK (continuity is DATA, not prose: code simulates it shot by shot and REJECTS any contradiction)
- Fix ONE set layout per location in "mekanlar" ("tarif_en": what is screen-left/right/background, light sources).
- "mekanlar[].noktalar": the fixed SPOTS of that place, 3-8 of them: [{"id": "table", "kisa": "the table", "tarif": "at the
  round marble table in the middle of the terrace, screen-centre"}]. "tarif" is an English place phrase that starts with a
  preposition (at / by / on / in / inside / beside / behind / in front of); "kisa" is its short name used in the state lines. Every person, vehicle and loose object is always at one spot (or in a hand).
- "mekanlar[].yakin": pairs of spot ids that are close enough to cross in ONE short shot: [["table", "curb"]]. Spots
  that are not paired are FAR: getting from one to the other needs a shot of at least 4 s (the walk is its action) or
  two shots. Build the geography SHORT from the start: what must be reached fast is right next to it (the van stops at
  the curb beside the table; the phone lies on the table, not across the room).
- "dunya" ONLY on part 1 and on a part that starts in a NEW place: everything present at its first frame, one entry each:
  {"ad": exact name (people: their etiket), "tur": "kisi|grup|tasit|esya", "yer": spot id,
   "durus": "present-tense verb phrase: sits at the marble table / stands / lies on his back / is parked",
   "hal": "short visible state: screen-left, facing the woman / side door closed / tipped onto its side" (a new
   "hal" REPLACES the old one: repeat what stays true, e.g. the screen side; held objects NEVER go in "hal", only in "elinde"),
   "elinde": ["names of the objects held"]}.
  An object held from the start is in its owner's "elinde" and gets its own entry {"ad", "tur": "esya"} with no "yer".
  Weapons and props NEVER go in "gorunus" (gorunus = body and clothes only). Unnamed crowds are one "grup" entry.
- EVERY shot has "degisim" = what is DIFFERENT at the END of that shot, one entry per changed thing:
  {"ad": "...", "yer": "new spot id", "durus": "...", "hal": "...", "elinde": [the full new list in the hands],
   "girer": true (comes into the scene now - give "tur" and "yer"), "cikar": true (leaves the scene on screen)}.
  Write only the keys that change. Nothing changes (a look, a line, a smile) -> "degisim": [].
  Picking up = the object enters "elinde" (it must be at the same or a near spot, or handed over in this shot by a
  person named in the shot). Dropping = it leaves "elinde" (it lies at the holder's spot unless you give the object its
  own "yer"). A person who walks to a new spot gets "yer" (and "durus" if the posture changes).
- "durum" is WRITTEN BY CODE from this data - never write it. A part in the same place starts exactly where the previous
  part ended (code carries everything over). Everything that enters stays in the world until it leaves on screen.
- TEXT = DATA: "aksiyon" shows every change in "degisim" (the person is named in that shot) and "degisim" holds every
  move, pick-up, drop, fall, entry and exit the "aksiyon" shows. A person named in a shot must be in the world then.
- PART BOUNDARY (checked by code): the next part starts from the LAST FRAME of this part. The LAST shot of every part
  except the final one is medium or wide (never a close-up) and names every person present at that moment.
- "esyalar": every object that matters to the story, with a precise look. Same clothes in every part unless the story
  changes them."""

def _kurallar_dunya(eski):
    """Eski kural metninden dünya defterli sürüm: CONTINUITY bloğu → WORLD BOOK; kural 1/5/6/12'nin durum/görünüş
    cümleleri veri diliyle."""
    bas = eski.index("CONTINUITY RULES")
    son = eski.index("LOGIC RULES")
    t = eski[:bas] + _KURAL_DUNYA + "\n\n" + eski[son:]
    degis = [
        ("""1. "durum" for EVERY part: the exact state of the world at its first frame - where each visible person is, their posture,
   and every prop the story has changed so far. It must carry over the END of the previous part.
   BAD (part 3, after part 2 ended with the table tipped over): "Omer and Ayla sit at the cafe table."
   GOOD: "The marble table lies on its side on the cobblestones, shattered tea glasses around it; Omer and Ayla crouch
   behind it." Something knocked down stays down; something broken stays broken; a man on the ground stays on the ground
   unless a shot shows him getting up.""",
         """1. The world book is the truth: something knocked down stays down (its "hal"/"durus" changed in a "degisim"),
   something broken stays broken, a man on the ground stays on the ground until a shot shows him getting up (a
   "degisim" with his new "durus"). Code writes every part's "durum" from it."""),
        ("""5. A weapon a person carries all along goes in his "gorunus" ("black baton in his right hand") so it exists from his
   first frame.""", """5. A weapon a person carries all along is in his "elinde" in "dunya" so it exists from his first frame (never in
   "gorunus")."""),
        ("""What a person holds in
   the shots matches his "gorunus" (gorunus says baton -> shots say baton, never knife).""",
         """What a person holds in
   the shots matches his "elinde" (elinde says baton -> shots say baton, never knife)."""),
        ("""Objects in hands: an object is held only if the "durum" says it is in that hand or a shot shows it being picked up
   (BAD: "he lifts the ball" when the ball rolled away and nobody picked it up).""",
         """Objects in hands: an object is held only if it is in that person's "elinde" (from "dunya" or an earlier "degisim")
   (BAD: "he lifts the ball" when the ball rolled away and nobody picked it up)."""),
        ("""- objects live in each part's "durum".""", """- objects live in "dunya" / "elinde"."""),
        ("""1. "durum" for EVERY part""", "1. x"),
    ]
    for a, b in degis[:-1]:
        assert a in t, a[:60]
        t = t.replace(a, b)
    return t


SEKANS_KURALLARI = _kurallar_dunya(SEKANS_KURALLARI_ESKI)


SEKANS_TALIMATI = """You are the head writer and director of a short film made with Seedance 2.5, a video model that makes
ONE continuous multi-shot sequence of 4–30 seconds per generation (several cuts inside one generation are fine and look
best). A non-expert describes, in Turkish, the film they imagine. Split it into PARTS ("sahneler"): one part = one
generation, usually 10–15 s (max 30 s), each with 2–6 numbered SHOTS (see TIME BUDGET) that have timestamps.

""" + SEKANS_KURALLARI.replace("{", "{{").replace("}", "}}") + """

CAMERA (human, never robotic): pick from {kameralar}. Use fast moves (crash zoom, whip pan) only on dramatic beats.
Never use the words perfect, 8k, masterpiece, ultra realistic.

FIELDS (English unless stated):
- "kare": the FIRST FRAME of the part as a self-contained still (place, light, each visible person's appearance and pose,
  position relative to the camera). It is drawn as an image first; it agrees with the world book at that moment.
- "cekimler": [{{"bas": 0, "son": 3, "kadraj": "wide|medium|close-up|extreme close-up|over-the-shoulder",
  "kamera": "one human camera move", "aksiyon": "ONE visible action, physical and concrete, with place and posture, at most 20 words",
  "olay": <story event number from 1, or null when there is no STORY BIBLE>,
  "replik": {{"kim": "etiket of the speaker", "metin": "Turkish line", "ton": "English delivery", "ekranda": false only for a voice from behind a mask / turned away}} or null,
  "tepki": "listener's physical reaction or empty", "degisim": [what changed at the end of this shot]}}] — shots cover 0..sure without gaps.
- "ses": {{"yakin": "close sounds (breath, footsteps, cloth)", "orta": "the key sound effects", "uzak": "ambience"}}.
- "ozet": the part in simple everyday Turkish (1–2 sentences) for the user. "merak": Turkish, the open question at its end.
- "oyuncular[].etiket": the exact name used in every English field and in the world book (saved people: their @Name;
  others: a short English label such as "the woman", "Masked man A").

GOOD EXAMPLE of the world book (2 parts in one place; only the continuity fields are shown):
"mekanlar": [{{"ad": "Kafe", "tarif": "...", "tarif_en": "small street cafe at noon, glass door screen-left, street with a curb screen-right",
  "noktalar": [{{"id": "table", "tarif": "at the round table in the middle of the terrace"}},
               {{"id": "curb", "tarif": "at the curb beside the terrace, screen-right"}},
               {{"id": "door", "tarif": "in the glass doorway of the cafe, screen-left"}}],
  "yakin": [["table", "curb"], ["table", "door"]]}}],
part 1: "dunya": [{{"ad": "the woman", "tur": "kisi", "yer": "table", "durus": "sits at the round table", "hal": "screen-left",
                    "elinde": ["red handbag"]}},
                   {{"ad": "red handbag", "tur": "esya"}},
                   {{"ad": "tea glass", "tur": "esya", "yer": "table", "durus": "stands on the tabletop"}}],
  shot 1 (0-3 s) "aksiyon": "The woman, seated at the round table, sips from the tea glass.", "degisim": []
  shot 2 (3-6 s) "aksiyon": "The thief runs in from the curb and yanks the red handbag from the woman's hands.",
     "degisim": [{{"ad": "the thief", "tur": "kisi", "girer": true, "yer": "table", "durus": "stands", "elinde": ["red handbag"]}},
                 {{"ad": "the woman", "elinde": []}}]
  shot 3 (6-10 s, medium) "aksiyon": "The woman jumps up from the table; the thief, at the table, turns toward the curb.",
     "degisim": [{{"ad": "the woman", "durus": "stands by the table"}}]
part 2 (same place: NO "dunya", code carries the state over):
  shot 1 (0-3 s) "aksiyon": "The thief sprints to the curb with the red handbag.", "degisim": [{{"ad": "the thief", "yer": "curb"}}]
  shot 2 (3-6 s) "aksiyon": "The thief jumps onto a scooter at the curb and speeds away down the street.",
     "degisim": [{{"ad": "the thief", "cikar": true}}]
  shot 3 (6-10 s) "aksiyon": "The woman, standing by the table, knocks the tea glass over; it shatters on the tabletop.",
     "degisim": [{{"ad": "tea glass", "durus": "lies on its side", "hal": "shattered"}}]
(The thief is in "oyuncular" with etiket "the thief". The red handbag leaves with him because he holds it.)

Before answering, check every part against LOGIC RULES 1-12, the TIME BUDGET, the EVENT MAP and the WORLD BOOK (every
"yer" is a spot id of that part's place; a far spot needs a 4 s shot; everything held was picked up near it), and fix what breaks.
Return ONLY JSON:
{{"baslik": "short Turkish title", "kanca": "Turkish: what grabs attention in second 1",
  "muzik": "English instrumental score prompt (mood changes in order)",
  "oyuncular": [{{"ad": "Turkish name", "etiket": "@Name or English label", "gorunus": "English body and clothes or empty for saved people",
                  "tarif": "same in simple Turkish", "cinsiyet": "erkek|kadın", "kisilik": "Turkish, 3-5 words",
                  "yuz_kapali": true only if the face is covered (balaclava, mask, visor)}}],
  "mekanlar": [{{"ad": "Turkish short name", "tarif": "Turkish", "tarif_en": "English set layout + light sources",
                 "noktalar": [{{"id": "short_id", "kisa": "the short name", "tarif": "English place phrase"}}], "yakin": [["id", "id"]]}}],
  "esyalar": [{{"ad": "Turkish", "tarif": "Turkish", "tarif_en": "English precise look"}}],
  "sahneler": [{{"ozet": "...", "mekan": "name from mekanlar", "sure": 12, "devam": false,
                 "dunya": [...] (part 1 and a new place only), "kare": "...",
                 "cekimler": [...], "ses": {{...}}, "merak": "...", "flashback": null, "kostum": {{}}}}],
  "notlar": ["Turkish note about anything simplified"]}}"""



def _sayi(x, vars_, alt, ust):
    try:
        return max(alt, min(ust, float(x)))
    except (TypeError, ValueError):
        return vars_


def _replik(r):
    if not isinstance(r, dict) or not str(r.get("metin") or "").strip():
        return None
    y = {"kim": str(r.get("kim") or "").strip(), "metin": str(r["metin"]).strip()[:140], "ton": str(r.get("ton") or "").strip()[:60]}
    if r.get("ekranda") is False:
        y["ekranda"] = False         # ekran dışı / maske arkasından ses: dudak eşleme yok
    return y


# ---- yüzü kapalı konuşan (12 Ara): maske/kar maskesi/vizör → replik ekran dışı ses, dudak eşleme YOK (Kling "No face
# detected"), istemde "face clearly visible" yazılmaz, kural 13 dinleyenin yüzüne uygulanır ----
_YUZ_ORTU = re.compile(r"\b(balaclavas?|ski[- ]masks?|masked|masks?|full[- ]face helmets?|helmets? with (?:a )?(?:dark |tinted |mirrored )?visor|"
                       r"visor (?:is )?down|(?:scarf|bandana|cloth|shemagh) (?:over|covering|pulled over) (?:his|her|their|the) (?:face|mouth|nose)|"
                       r"face (?:is )?(?:covered|hidden)|veiled|veil over|niqab|gas masks?)\b", re.I)


def yuz_kapali(o):
    """Oyuncunun yüzü kapalı mı: planlayıcının `yuz_kapali: true`su ya da görünüş/etiketten (balaclava, mask, visor…)."""
    if not isinstance(o, dict):
        return False
    return o.get("yuz_kapali") is True or bool(_YUZ_ORTU.search(" ".join([str(o.get("gorunus") or ""), _ad(o)])))


def _konusan(plan, kim):
    kim = str(kim or "").strip()
    return next((o for o in plan.get("oyuncular") or [] if isinstance(o, dict) and kim and kim in (_ad(o), str(o.get("ad") or "").strip())), None)


def ekranda_mi(plan, c):
    """Replik konuşanın yüzünde mi (dudak eşleme yapılır)? Yüzü kapalıysa ya da planda ekranda:false ise hayır."""
    r = c.get("replik") if isinstance(c.get("replik"), dict) else None
    if not r or _bos(r.get("metin")):
        return False
    return r.get("ekranda") is not False and not yuz_kapali(_konusan(plan, r.get("kim")))


def replik_bayraklari(plan):
    """Kodla kesin: yüzü kapalı konuşanın repliği ekranda:false; oyuncuya yuz_kapali:true. Değişen çekimler [(parça, çekim)]."""
    degisen = []
    for o in plan.get("oyuncular") or []:
        if isinstance(o, dict) and yuz_kapali(o) and o.get("yuz_kapali") is not True:
            o["yuz_kapali"] = True
    for n, s in enumerate(plan.get("sahneler") or [], 1):
        for i, c in enumerate((s or {}).get("cekimler") or [], 1):
            r = c.get("replik") if isinstance(c, dict) and isinstance(c.get("replik"), dict) else None
            if r and not _bos(r.get("metin")) and yuz_kapali(_konusan(plan, r.get("kim"))) and r.get("ekranda") is not False:
                r["ekranda"] = False
                degisen.append((n, i))
    return degisen


def _dinleyen(plan, c, kim):
    metin = " ".join([str(c.get("aksiyon") or ""), str(c.get("tepki") or "")])
    return next((_ad(o) for o in plan.get("oyuncular") or [] if isinstance(o, dict) and _ad(o) and _ad(o) != kim
                 and _gecer(_ad(o), metin)), None)


def _olay_no(x):
    try:
        n = int(x)
        return n if n >= 1 else None
    except (TypeError, ValueError):
        return None


def _dunya_norm(x, degisim=False):
    """dunya / degisim listesini güvenli biçime getirir (yalnız verilen anahtarlar; degisim'de yazılmayan = değişmedi)."""
    out = []
    for e in x or []:
        if not isinstance(e, dict) or _bos(e.get("ad")):
            continue
        y = {"ad": re.sub(r"\s+", " ", str(e["ad"])).strip()[:60]}
        tur = str(e.get("tur") or "").strip().lower()
        if tur in ("kisi", "kişi", "esya", "eşya", "tasit", "taşıt", "grup"):
            y["tur"] = {"kişi": "kisi", "eşya": "esya", "taşıt": "tasit"}.get(tur, tur)
        for k in ("yer", "durus", "hal"):
            if k in e and e[k] is not None and not (degisim is False and _bos(e[k])):
                y[k] = temizle(str(e[k])).strip()[:120]
        if isinstance(e.get("elinde"), list):
            y["elinde"] = [re.sub(r"\s+", " ", str(v)).strip()[:60] for v in e["elinde"] if not _bos(v)]
        for k in ("girer", "cikar"):
            if degisim and e.get(k) is True:
                y[k] = True
        out.append(y)
    return out[:20]


def _mekan_norm(m):
    y = {a: str(m.get(a) or "").strip() for a in ("ad", "tarif", "tarif_en")}
    nok = [{"id": str(n.get("id")).strip()[:30], "tarif": temizle(str(n.get("tarif") or "")).strip()[:160],
            **({"kisa": temizle(str(n["kisa"])).strip()[:60]} if not _bos(n.get("kisa")) else {})}
           for n in m.get("noktalar") or [] if isinstance(n, dict) and not _bos(n.get("id"))]
    if nok:
        y["noktalar"] = nok[:12]
        y["yakin"] = [[str(a).strip(), str(b).strip()] for a, b in (p for p in m.get("yakin") or []
                                                                     if isinstance(p, (list, tuple)) and len(p) == 2)][:40]
    return y


def cekimleri_duzelt(cekimler, sure):
    """Çekimleri sıraya koyar, 0..sure aralığına yayar, boşluk/çakışmayı giderir."""
    temiz = []
    for c in cekimler or []:
        if not isinstance(c, dict) or not (c.get("aksiyon") or c.get("replik")):
            continue
        temiz.append({"bas": _sayi(c.get("bas"), 0, 0, 30), "son": _sayi(c.get("son"), 0, 0, 30),
                      "kadraj": str(c.get("kadraj") or "medium").strip()[:40], "kamera": temizle(str(c.get("kamera") or "handheld follow"))[:80],
                      "aksiyon": temizle(str(c.get("aksiyon") or "")), "replik": _replik(c.get("replik")),
                      "tepki": str(c.get("tepki") or "").strip()[:200], "olay": _olay_no(c.get("olay"))})
        if isinstance(c.get("degisim"), list):
            temiz[-1]["degisim"] = _dunya_norm(c["degisim"], degisim=True)
    if not temiz:
        return [{"bas": 0, "son": sure, "kadraj": "medium", "kamera": "slow push-in", "aksiyon": "", "replik": None, "tepki": ""}]
    temiz.sort(key=lambda c: c["bas"])
    for n, c in enumerate(temiz):
        c["bas"] = 0.0 if n == 0 else temiz[n - 1]["son"]
        son = temiz[n + 1]["bas"] if n + 1 < len(temiz) else sure
        c["son"] = round(max(c["bas"] + 0.8, min(son, sure) if n + 1 < len(temiz) else sure), 2)
    temiz[-1]["son"] = float(sure)
    return temiz


def sekans_duzelt(plan, kameralar=None):
    """Senaristin JSON'unu güvenli hâle getirir. Eski arayüzle uyum: her parça bir 'sahne' (kare/hareket/replik/efekt)."""
    sahneler = []
    for s in plan.get("sahneler") or []:
        if not isinstance(s, dict) or not (s.get("kare") or s.get("ozet")):
            continue
        sure = int(round(_sayi(s.get("sure"), 12, 4, 30)))
        cek = cekimleri_duzelt(s.get("cekimler"), sure)
        ses = s.get("ses") if isinstance(s.get("ses"), dict) else {}
        fb = s.get("flashback") if isinstance(s.get("flashback"), dict) else None
        if fb:
            fb = {"zaman": _sayi(fb.get("zaman"), sure / 2, 0.5, sure - 0.5), "tarif": str(fb.get("tarif") or "").strip(),
                  "gorsel": fb.get("gorsel"), "sure": _sayi(fb.get("sure"), 1.5, 1, 2.5)}
        ilk_replik = next((c["replik"] for c in cek if c["replik"]), None)
        sahneler.append({
            "id": s.get("id") or uuid.uuid4().hex[:6], "ozet": str(s.get("ozet") or "").strip(), "mekan": str(s.get("mekan") or "").strip(),
            "sure": sure, "devam": bool(s.get("devam")) and bool(sahneler), "yerlesim": str(s.get("yerlesim") or "").strip(),
            "durum": temizle(str(s.get("durum") or "")),
            "kare": temizle(str(s.get("kare") or "")), "cekimler": cek,
            "ses": {k: str(ses.get(k) or "").strip() for k in ("yakin", "orta", "uzak")},
            "merak": str(s.get("merak") or "").strip(), "flashback": fb,
            "kostum": {str(k): str(v) for k, v in (s.get("kostum") or {}).items()} if isinstance(s.get("kostum"), dict) else {},
            **({"dunya": _dunya_norm(s["dunya"])} if isinstance(s.get("dunya"), list) and s["dunya"] else {}),
            # eski arayüz/akışla uyum
            "hareket": " ".join(c["aksiyon"] for c in cek)[:600], "replik": ilk_replik, "efekt": ses.get("orta") or ses.get("uzak") or "",
            "kamera": "yok"})
    if not sahneler:
        raise HTTPException(502, "Plan boş döndü; hikâyeyi biraz daha açık yazıp tekrar dene.")

    def liste(x, alanlar):
        return [{a: str(o.get(a) or "").strip() for a in alanlar} for o in (x or []) if isinstance(o, dict) and o.get("ad")][:8]
    for n in range(1, len(sahneler)):      # aynı mekânda dunya yazılmaz: başlangıç = önceki parçanın sonu (kod taşır)
        if sahneler[n]["mekan"] == sahneler[n - 1]["mekan"]:
            sahneler[n].pop("dunya", None)
    cikti = {"motor": "sekans", "baslik": str(plan.get("baslik") or "Filmim")[:60], "kanca": str(plan.get("kanca") or "").strip(),
            "muzik": str(plan.get("muzik") or "").strip(), "mekan": "",
            "oyuncular": plan.get("oyuncular") or [],
            "mekanlar": [_mekan_norm(m) for m in plan.get("mekanlar") or [] if isinstance(m, dict) and m.get("ad")][:8],
            "esyalar": liste(plan.get("esyalar"), ("ad", "tarif", "tarif_en")),
            "varliklar": plan.get("varliklar") if isinstance(plan.get("varliklar"), dict) else {},
            "sahneler": sahneler[:10], "notlar": [str(n) for n in (plan.get("notlar") or [])][:5]}
    replik_bayraklari(cikti)
    if dunya_var(cikti) and cikti["mekanlar"]:
        dunya_uygula(cikti)
    return cikti


def _sahte_senaryolu(etiketler, senaryo):
    """Sahte mod, senaryo verilince: her olay bir çekim (olay no), senaryodaki replikler aynen, konuşanlar oyuncu,
    dünya defterli (noktalar + dunya + degisim), kapıdan temiz geçer."""
    olaylar = [str(o) for o in senaryo.get("olaylar") or []]
    try:
        sure = float(senaryo.get("sure") or 20)
    except (TypeError, ValueError):
        sure = 20.0
    parca = 1 if sure <= 15 else max(2, round(sure / 12))
    parca = max(1, min(parca, len(olaylar)))
    ps = int(max(MOTOR_SURE[0], min(MOTOR_SURE[1], round(sure / parca))))
    kahraman = etiketler[0][1] if etiketler else "Kahraman"
    kisiler = [kahraman]
    satirlar = []          # olay başına (konuşan etiketi, replik) ya da None
    for o in olaylar:
        m = re.search(r"([A-ZÇĞİÖŞÜ@][\wçğıöşüÇĞİÖŞÜ]*)\s*:\s*[\"“]([^\"”]{2,})[\"”]", o)
        if not m:
            satirlar.append(None)
            continue
        ad = m.group(1)
        et = next((e[1] for e in etiketler if e[1].lstrip("@").replace("_", " ").lower() == ad.lstrip("@").lower()), ad)
        if et not in kisiler:
            kisiler.append(et)
        satirlar.append((et, m.group(2).strip()))
    # olayları parçalara sırayla dağıt (her parçada ≥1 çekim, bütçe floor(ps/2.5))
    dagit = [[] for _ in range(parca)]
    for k in range(len(olaylar)):
        dagit[min(parca - 1, k * parca // len(olaylar))].append(k + 1)
    sahneler = []
    for n, olaylari in enumerate(dagit):
        adim = ps / len(olaylari)
        cek = []
        for j, o in enumerate(olaylari):
            r = satirlar[o - 1]
            kim = r[0] if r else kahraman
            diger = next((x for x in kisiler if x != kim), None)
            aksiyon = (f"{kim}, standing at the café table, turns toward {diger}." if diger
                       else f"{kim}, standing at the café table, raises one hand.")
            cek.append({"bas": round(j * adim, 2), "son": round((j + 1) * adim, 2) if j + 1 < len(olaylari) else ps,
                        "kadraj": "medium", "kamera": "handheld follow", "aksiyon": aksiyon, "olay": o,
                        "replik": {"kim": kim, "metin": r[1], "ton": "warm"} if r else None, "tepki": "", "degisim": []})
        sahneler.append({"ozet": " ".join(olaylar[o - 1] for o in olaylari)[:300], "mekan": "Kafe", "sure": ps, "devam": n > 0,
                         "kare": f"{kahraman} standing at a round table on the riverside café terrace at golden hour.",
                         "merak": "Sonra ne olacak?", "cekimler": cek,
                         "ses": {"yakin": "breath", "orta": "cups clink", "uzak": "street ambience"}, "flashback": None,
                         **({"dunya": [{"ad": k, "tur": "kisi", "yer": "masa", "durus": "stands"} for k in kisiler]
                             + [{"ad": "red leather handbag", "tur": "esya", "yer": "masa", "durus": "lies on the tabletop"}]} if n == 0 else {})})
    oy = []
    for k in kisiler:
        kayitli = next((e for e in etiketler if e[1] == k), None)
        oy.append({"ad": k.lstrip("@"), "etiket": k, "gorunus": "" if kayitli else "young adult in casual clothes",
                   "tarif": "" if kayitli else "gündelik giyimli genç", "cinsiyet": "kadın"})
    return {"baslik": "Sahte sekans", "kanca": "ilk saniyede sorun", "muzik": "tense strings", "oyuncular": oy,
            "mekanlar": [{"ad": "Kafe", "tarif": "nehir kenarı kafe", "tarif_en": "riverside café, river screen-left, sun behind",
                          "noktalar": [{"id": "masa", "tarif": "at a round table on the riverside café terrace"},
                                       {"id": "kapi", "tarif": "in the café doorway, screen-right"}],
                          "yakin": [["masa", "kapi"]]}],
            "esyalar": [{"ad": "Çanta", "tarif": "kırmızı deri çanta", "tarif_en": "red leather handbag with gold clasp"}],
            "sahneler": sahneler, "notlar": []}


def sahte_sekans(metin, etiketler, senaryo=None):
    """Sahte mod planı: Türkçe özetler hikâyeden, İngilizce alanlar kurallara uygun (kapıdan geçer). Senaryo verilirse
    onun olaylarına/repliklerine uyar (olay_denetle de yeşil)."""
    if isinstance(senaryo, dict) and senaryo.get("olaylar"):
        return _sahte_senaryolu(etiketler, senaryo)
    parcalar = [p.strip() for p in re.split(r"[.!?]", metin) if len(p.strip()) > 3][:4] or [metin]
    kim = etiketler[0][1] if etiketler else "Kahraman"
    return {"baslik": "Sahte sekans", "kanca": "ilk saniyede sorun", "muzik": "tense strings",
            "oyuncular": [{"ad": e[1][1:], "etiket": e[1], "gorunus": "", "cinsiyet": "kadın"} for e in etiketler]
            or [{"ad": "Kahraman", "etiket": None, "gorunus": "young man, red jacket", "tarif": "kırmızı ceketli genç", "cinsiyet": "erkek"}],
            "mekanlar": [{"ad": "Kafe", "tarif": "nehir kenarı kafe", "tarif_en": "riverside café, river screen-left, sun behind",
                          "noktalar": [{"id": "masa", "tarif": "at a round table on the riverside café terrace"},
                                       {"id": "korkuluk", "tarif": "by the railing above the river, screen-left"},
                                       {"id": "kapi", "tarif": "in the café doorway, screen-right"}],
                          "yakin": [["masa", "korkuluk"], ["masa", "kapi"]]}],
            "esyalar": [{"ad": "Çanta", "tarif": "kırmızı deri çanta", "tarif_en": "red leather handbag with gold clasp"}],
            "sahneler": [{"ozet": p, "mekan": "Kafe", "sure": 10, "devam": n > 0, "yerlesim": f"{kim} centre, facing the camera",
                          "durum": f"{kim} stands at a round table on the riverside café terrace, the red leather handbag on the table.",
                          "kare": f"{kim} standing at a round table on the riverside café terrace at golden hour (fake frame {n + 1}), perfect 8k",
                          "merak": "Sonra ne olacak?",
                          **({"dunya": [{"ad": kim, "tur": "kisi", "yer": "masa", "durus": "stands"},
                                        {"ad": "red leather handbag", "tur": "esya", "yer": "masa", "durus": "lies on the tabletop"}]}
                             if n == 0 else {}),
                          "cekimler": [{"bas": 0, "son": 4, "kadraj": "close-up", "kamera": "handheld follow",
                                        "aksiyon": f"{kim} stands at the café table and calls out (fake part {n + 1}).",
                                        "replik": {"kim": kim, "metin": "Dur! Çantam!", "ton": "shouting"}, "tepki": "", "degisim": []},
                                       {"bas": 4, "son": 10, "kadraj": "medium", "kamera": "slow push-in",   # son çekim orta plan (parça sınırı)
                                        "aksiyon": f"{kim}, standing at the table with the river behind, catches a breath.",
                                        "replik": None, "tepki": "swallows, looks away", "degisim": []}],
                          "ses": {"yakin": "breath", "orta": "cup shatters", "uzak": "street ambience"},
                          "flashback": {"zaman": 5, "tarif": "childhood memory"} if n == 0 else None}
                         for n, p in enumerate(parcalar)], "notlar": []}


# ---------------- Adım 3: Seedance prompt şablonu ----------------
def _kimler(plan, s):
    """Bu parçada görünen kişiler (etiket ya da ad) — metinlerde geçenler."""
    metin = " ".join([s.get("kare", ""), s.get("yerlesim") or "", s.get("durum") or ""] + [c.get("aksiyon", "") + json.dumps(c.get("replik") or {}, ensure_ascii=False)
                                                                   for c in s.get("cekimler") or []])
    kim = []
    for o in plan.get("oyuncular") or []:
        ad = o.get("etiket") or o.get("ad")
        if ad and (ad in metin or (o.get("ad") and o["ad"] in metin)) and ad not in kim:
            kim.append(ad)
    return kim


def seedance_prompt(plan, s, ref_satirlari, ilk_kare_no=None, devam=False, ses_satirlari=(), ses_yolu="a"):
    """PLAN_FILM adım 3'teki şablon: referanslar → sahne/düzen → ışık+CTLT → numaralı çekimler → diyalog kuralları →
    SES bölümü → yasaklar. Türkçe diyalog; ses örnekleri yalnız tını referansı."""
    p = ["REFERENCES:"]
    p += ref_satirlari
    if devam:
        p.append("@Video1: the end of the PREVIOUS part. Continue seamlessly from its last frame — same people, clothes, "
                 "positions, light and camera side; the new action starts right after that frame.")
    p += list(ses_satirlari)
    if ilk_kare_no:
        p.append(f"@Image{ilk_kare_no} is the FIRST FRAME of this sequence: start exactly from it.")
    kim = _kimler(plan, s)
    mekan = next((m for m in plan.get("mekanlar") or [] if m.get("ad") == s.get("mekan")), None)
    p.append("")
    p.append("SCENE: " + (_yer_satiri(mekan) or s.get("mekan") if mekan else (plan.get("mekan") or "")))
    # Yerleşim AYRI yazılmaz: tek gerçek durum satırıdır (ayrı STAGING bloğu durumla çelişiyordu — 11 Ara gerçek deneme).
    durum = s.get("durum") or s.get("yerlesim")
    if durum:
        p.append("STATE AT THE FIRST FRAME (keep it true until a shot changes it): " + durum.rstrip(". ") + ".")
    p.append("The camera stays on ONE side of the action for the whole sequence.")
    if kim:
        p.append(f"Characters in this scene: ONLY {', '.join(kim)}" + (" (plus anonymous passers-by far in the background)." if mekan else "."))
    p.append("Each character is ONE complete person with a head and a face, appearing once.")
    gorunus = [f"{o.get('etiket') or o.get('ad')}: {o['gorunus']}" for o in plan.get("oyuncular") or []
               if o.get("gorunus") and (o.get("etiket") or o.get("ad")) in kim]
    if gorunus:
        p.append("APPEARANCE (identical in every shot): " + "; ".join(gorunus) + ".")
    for et, var in (s.get("kostum") or {}).items():
        p.append(f"{et} wears the \"{var}\" outfit from their outfit sheet.")
    p.append(CTLT)
    p.append("")
    p.append(f"SHOTS ({s.get('sure', 10)} s total, cuts between shots):")
    for n, c in enumerate(s.get("cekimler") or [], 1):
        cer = ", ".join(x for x in (c.get("kadraj"), c.get("kamera")) if x)
        satir = f"Shot {n} ({c['bas']:g}–{c['son']:g} s)" + (f", {cer}" if cer else "") + f": {_cumle(c.get('aksiyon'))}"
        if c.get("replik"):
            r = c["replik"]
            satir += f" {r['kim']} says" + (f" ({r['ton']})" if r.get("ton") else "") + f": \"{r['metin']}\""
            if not ekranda_mi(plan, c):
                dn = _dinleyen(plan, c, r.get("kim"))
                satir += (" (voice from behind the mask" if yuz_kapali(_konusan(plan, r.get("kim"))) else " (voice only") + \
                    (f"; {dn}'s face stays clearly visible)" if dn else ")")
            elif ses_yolu == "b":
                satir += " (lips move clearly, face toward the camera)"
        if c.get("tepki"):
            satir += f" Listener reacts: {_cumle(c['tepki'])}"
        p.append(satir)
    p.append("")
    p.append("DIALOGUE: only ONE mouth moves at a time; the listener reacts physically, mouth closed. "
             "Lines are spoken exactly as written. ALL DIALOGUE IS IN TURKISH, with natural Turkish pronunciation.")
    ses = s.get("ses") or {}
    katman = [f"{ad}: {ses[k]}" for k, ad in (("yakin", "near"), ("orta", "mid"), ("uzak", "far")) if ses.get(k)]
    if ses_yolu == "a":
        p.append("AUDIO: " + ("; ".join(katman) + ". " if katman else "") + "Natural room tone, dialogue clear and in front.")
    p.append(NEGATIF)
    return bicim(temizle("\n".join(x for x in p if x is not None)))


def kare_metni(s):
    """Parçanın ilk kare tarifi: 'kare'; yoksa başlangıç durumu + ilk çekimin eylemi; o da yoksa mekân/özet."""
    k = str((s or {}).get("kare") or "").strip()
    if k:
        return k
    cek = [c for c in (s or {}).get("cekimler") or [] if isinstance(c, dict)]
    ilk = str(cek[0].get("aksiyon") or "").strip() if cek else ""
    parca = [x.rstrip(". ") + "." for x in (str(s.get("durum") or "").strip(), ilk) if x]
    return " ".join(parca) or str(s.get("mekan") or s.get("ozet") or "a cinematic scene").strip()


def _yer_satiri(mekan):
    """Mekân tarifi + (dünya defterli planda) noktaların tarifleri: durumdaki 'at the curb, screen-right' modelin
    zihnindeki haritaya otursun."""
    t = str(mekan.get("tarif_en") or mekan.get("tarif") or "").strip()
    nok = [str(n.get("tarif") or "").strip().rstrip(".") for n in mekan.get("noktalar") or [] if isinstance(n, dict) and n.get("tarif")]
    if nok:
        t = (t.rstrip(". ") + ". " if t else "") + "Key spots: " + "; ".join(nok) + "."
    return t


def _cumle(x):
    """Cümleyi tek noktayla bitirir ('…smiles..' / '…smiles' → '…smiles.')."""
    x = str(x or "").strip()
    return (x.rstrip(" .") + ".") if x and x[-1] not in "!?\"”" else x


_BICIM = [(re.compile(r"(?<![.…])\.{2}(?!\.)"), "."), (re.compile(r"\s+([.,;:!?])"), r"\1"), (re.compile(r",\s*\."), "."),
          (re.compile(r"\.\s*,"), ","), (re.compile(r"([;:])\s*\."), "."), (re.compile(r"[ \t]{2,}"), " ")]


def bicim(metin):
    """Modele giden metindeki biçim hataları (çift nokta, boşluk+nokta, ',.') — tırnak içi (konuşma) dokunulmaz."""
    parcalar, son = [], 0
    for m in _TIRNAK.finditer(metin or ""):
        parcalar += [("d", metin[son:m.start()]), ("t", m.group(0))]
        son = m.end()
    parcalar.append(("d", (metin or "")[son:]))
    out = []
    for tur, x in parcalar:
        if tur == "d":
            for rx, yeni in _BICIM:
                x = rx.sub(yeni, x)
        out.append(x)
    return "".join(out)


# ---------------- mantık kuralları: yerel, ücretsiz, kesin denetim (FILM_KURALLARI.md) ----------------
# Her bulgu: {sahne (0'dan; -1 = genel), sahne_id, tur: "kural"|"teknik", kural: no|None, sorun, oneri, onarim: "kod"|"model"}.
# kapi.py bu listeyi kullanır: "kod" olanları kendisi kesin onarır, "model" olanları yapay zekâya yeniden yazdırır.
MOTOR_SURE = (4, 30)          # Seedance 2.5 ve MAGI-2: parça başına 4–30 sn
KONUSMA_HIZI = 2.5            # Türkçe ~2.5 kelime/sn
REPLIK_EN_AZ = 2.5            # konuşmalı çekim en az 2.5 sn (yüz net + dudak eşleme)
CEKIM_EN_AZ = 2.0             # her çekim en az 2 sn: 1 sn'ye eylem sığmaz (11 Ara gerçek deneme: 1 sn'lik 9 çekim)
CEKIM_PAYI = 2.5              # parça başına en çok floor(süre / 2.5) çekim
KELIME_TABAN, KELIME_SN = 18, 6   # çekim aksiyonu en çok 18 + 6 × süre kelime (2 sn → 30); planlayıcıya "≤ 25" denir


def cekim_butcesi(sure):
    """Parçanın en çok çekim (= görünür eylem) sayısı."""
    try:
        sure = float(sure)
        if sure < 5:    # 4 sn'lik (motorun en kısası) parça: 2 × 2 sn de olur; floor(4/2.5)=1 gereksiz katı
            return max(1, int(sure // CEKIM_EN_AZ))
        return max(1, int(sure // CEKIM_PAYI))
    except (TypeError, ValueError):
        return 1
_OLUMSUZ = re.compile(r"\b(no|not|without|empty|never|nobody|none|nothing|don't|doesn't|isn't|aren't|can't|cannot)\b", re.I)
_SAYI = re.compile(r"\bexactly\b|\b(two|three|four|five|six|\d+)\s+(masked\s+)?(men|people|guys|attackers|guards|soldiers|women)\b", re.I)
_SILAH = re.compile(r"\b(rifle|gun|pistol|knife|sword|bat|baton|weapon)s?\b", re.I)
_AKIBET = re.compile(r"\b(fires?|shoots?|drops?|lands?|throws?|falls?|slung|holsters?|takes?|grabs?|rips?|lies|lying|kicks?|"
                     r"knocks?|sends?|lowers?|keeps?|holds?|holding|carry|carrying|clatters?|stays?)\b", re.I)
# sopa/bıçak için "elinde tutuyor / savuruyor" da akıbettir (kullanılıyor); tüfek/tabancada değil: nişan alıp ateş etmeyen silah = kural 9
_AKIBET_EL = re.compile(_AKIBET.pattern[:-3] + r"|carries|swings?|swinging|raises?|raised|grips?|gripping|stabs?|slashes|strikes?|"
                        r"hits?|blocks?|in (his|her|their) hands?|in hand|hanging)\b", re.I)
_ATESLI = re.compile(r"\b(rifle|gun|pistol)s?\b", re.I)
_EYLEM_AYRAC = re.compile(r",\s*(then\s+)?(?=[a-z]+s\b)|;|\bthen\b", re.I)
_TR_KELIME = re.compile(r"\S*[ğışĞİŞ]\S*|(?<!\S)(?!(?i:façade|facades?|garçon|soupçon|curaçao|über|doppelgänger|françois\w*|müller)\b)\S*[çöüÇÖÜ]\S*|(?<!['’\w])(?i:ve|bir|ile|gibi|ama|sonra|daha|olan|oluyor|yapıyor|ediyor|bakıyor|duruyor|oturuyor|geliyor|gidiyor|masada|yerde)(?!\w)")  # re.I yok: ı/İ eşlemesi i'yi yakalar; ç/ö/ü yabancı alıntılar serbest
_TIRNAK = re.compile(r"\"[^\"]*\"|“[^”]*”|«[^»]*»|„[^“”]*[“”]")
_YER_TUTUCU = re.compile(r"\{[^{}]*\}|\b(undefined|NaN|None)\b|^\s*(none|null|nan)\s*$", re.I)
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")
_REPLIK_TIRNAK = re.compile(r"[\"“”«»„]")
_DURUS = re.compile(r"\b(stand(s|ing)?|stood|sit(s|ting)?|seated|sat|crouch(es|ed|ing)?|kneel(s|ing)?|knelt|lie|lies|lying|lay|"
                    r"walk(s|ing)?|run(s|ning)?|ran|rises?|rising|lean(s|ing)?|steps?|stepping|jumps?|jumping|charges?|"
                    r"charging|lunges?|lunging|falls?|falling|squat(s|ting)?|sprawl(s|ed|ing)?|hang(s|ing)?|climbs?|climbing|"
                    r"drives?|driving|rides?|riding|dances?|dancing|swims?|swimming|floats?|floating|upright|"
                    r"on (his|her|their) (knees|back|feet|side))\b", re.I)
_YER = re.compile(r"\b(on|in|at|behind|beside|by|inside|against|near|under|next to|in front of|along|across|onto|into|through|"
                  r"between|outside|atop)\s+(the|a|an|his|her|their|its|\w+)", re.I)
_YUZ_YOK = re.compile(r"\b(from behind|back to (the )?camera|back turned|turns? (his|her|their) back|rear view|seen from the back|"
                      r"silhouetted?|face hidden|face covered|off[- ]screen)\b", re.I)
def _baskasi_sil(metin, konusan, adlar):
    """Yüz denetimi konuşana bakar: başka birinin siluet/arkası ("Selma's silhouette in the background",
    "with Ali's back to camera") konuşanın yüzünü gizlemez → o ifadeler silinir."""
    for ad in adlar:
        if ad and ad != konusan:
            metin = re.sub(_adla(ad) + r"(?:'s|’s)?\s+(?:\w+\s+){0,2}?(silhouetted?|back(?: turned)?)\b", " ", metin, flags=re.I)
            metin = re.sub(_adla(ad) + r",?\s+(?:seen\s+)?from behind\b", " ", metin, flags=re.I)
            metin = re.sub(r"\b(?:over|from behind)\s+" + _adla(ad) + r"(?:'s|’s)?", " ", metin, flags=re.I)   # kamera dinleyicinin arkasında
    return metin


_GENIS = re.compile(r"\b(wide|establishing|aerial|long shot|drone)\b", re.I)
_MEKAN_SOZ = ("terrace|café|cafe|restaurant|bistro|bar|pub|shop|store|market|station|platform|bridge|river|riverbank|quay|harbou?r|"
              "beach|park|garden|square|plaza|alley|street|road|highway|rooftop|roof|balcony|kitchen|bedroom|bathroom|office|"
              "classroom|hallway|corridor|lobby|staircase|elevator|warehouse|garage|forest|field|mountain|desert|church|mosque|"
              "palace|museum|hospital|airport|awning|tower|courtyard|library|hotel|apartment|house|school|stadium|gym|subway|"
              "metro|tunnel|pier|dock|lake|shore|cliff|village|farm|barn|cave")
_MEKAN_RE = re.compile(rf"\b({_MEKAN_SOZ})s?\b", re.I)
_W = r"(?!(?:the|a|an|his|her|their|its|beside|on|at|in|with|from|of|to|by|and|onto|into|near|behind)\b)[a-z-]+"
_NP = rf"({_W}(?:\s+{_W}){{0,3}}?(?:\s+and\s+{_W}(?:\s+{_W}){{0,2}}?)?)"
_NESNE_DEGISIM = [
    re.compile(r"\b(?:tips?|tipping|knocks?|knocking|topples?|toppling|overturns?|overturning|flips?|flipping|kicks?|kicking|"
               r"pushes|pushing|throws?|throwing|smash(?:es)?|smashing|drops?|dropping)\s+(?:over\s+)?(?:the|a|an|his|her|their|its)\s+"
               + _NP + r"\s+(?:over|onto|on|to|down|off|across|into|aside|away|from)\b", re.I),
    re.compile(r"\b(?:the|a|an|his|her|their|its)\s+" + _NP + r"\s+(?:falls?|falling|fell|shatters?|shattering|shattered|"
               r"breaks?|broke|smashes|topples?|crash(?:es)?|collapses?|tips over|clatters?|drops?|lands?)\b", re.I)]
_NESNE_DEGIL = {"man", "men", "woman", "women", "guy", "person", "people", "boy", "girl", "hand", "hands", "head", "arm", "arms",
                "leg", "legs", "body", "face", "eyes", "camera", "they", "it", "them", "he", "she", "him", "so", "light", "sun", "door", "side", "back", "shot", "kick", "fist"}
_SAGLAM = re.compile(r"\b(upright|standing|stands|intact|unbroken|whole|neatly|in place|full)\b", re.I)
_YERDE = re.compile(r"\b(lies|lie|lying|sprawled|slumped|on the ground|on the floor|motionless|unconscious|knocked out)\b", re.I)
_AYAKTA = re.compile(r"\b(stands?|standing|walks?|walking|runs?|running|charges?|charging|sits?|sitting|seated)\b", re.I)
_SAC_GRUP = {"blonde": "açık", "blond": "açık", "golden": "açık", "platinum": "açık", "black": "koyu", "dark": "koyu",
             "brown": "koyu", "chestnut": "koyu", "brunette": "koyu", "red": "kızıl", "ginger": "kızıl", "auburn": "kızıl",
             "grey": "gri", "gray": "gri", "white": "gri", "silver": "gri"}
_SAC = re.compile(r"\b(blonde?|golden|platinum|black|dark|brown|chestnut|brunette|red|ginger|auburn|grey|gray|white|silver|"
                  r"short|long)\b((?:[\s-]+(?!and\b|or\b|with\b)[a-z]+){0,2})[\s-]+hair\b", re.I)


def _bos(x):
    return x is None or (isinstance(x, str) and x.strip().lower() in ("", "none", "null", "undefined", "nan"))


def _ad(o):
    """Oyuncunun metinde geçen adı: etiket (ör. 'Masked man A', '@Ayşe') yoksa ad."""
    et = o.get("etiket")
    return str(et).strip() if not _bos(et) else str(o.get("ad") or "").strip()


def _gecer(et, metin):
    """'Masked man A, B and C' yazımı B ve C'yi de sayar (ön ek + tek harf/kelime)."""
    if not et:
        return False
    if et in metin or (et[:1].islower() and (et[:1].upper() + et[1:]) in metin):   # "the old man" ↔ cümle başı "The old man"
        return True
    on, _, son = et.rpartition(" ")
    return bool(on) and on in metin and re.search(rf"\b{re.escape(son)}\b", metin) is not None


def _takmalar(et, metin):
    """Kişinin bu metindeki adları: tam ad + (tam ad metinde geçiyorsa) 'A' gibi tek harf."""
    sonuc = [et]
    on, _, son = et.rpartition(" ")
    if on and re.fullmatch(r"[A-Z]", son) and on in metin:
        sonuc.append(son)
    return sonuc


def _adla(takma):
    return rf"(?<![\w@]){re.escape(takma)}(?!\w)"


def _adlar(plan):
    """İngilizce metinden çıkarılacak özel adlar (kişi, mekân, eşya adları Türkçe olabilir)."""
    adlar = set()
    for o in plan.get("oyuncular") or []:
        for k in ("ad", "etiket"):
            if isinstance(o, dict) and not _bos(o.get(k)):
                adlar.add(str(o[k]).strip())
    for x in (plan.get("mekanlar") or []) + (plan.get("esyalar") or []):
        if isinstance(x, dict) and not _bos(x.get("ad")):
            adlar.add(str(x["ad"]).strip())
    return sorted(adlar, key=len, reverse=True)


def _sade(metin, adlar=()):
    """Tırnak içi (konuşma), @etiketler ve özel adlar çıkarılmış metin: İngilizce denetimleri bunun üzerinde çalışır."""
    m = _TIRNAK.sub(" ", str(metin or ""))
    m = re.sub(r"@\w+", " ", m)
    for a in adlar:
        m = re.sub(_adla(a), " ", m)
    return m


def _en_alanlar(s):
    """Parçanın modele giden İngilizce alanları: [(Türkçe alan adı, metin, çekim no|None)]."""
    alanlar = [("başlangıç durumu", s.get("durum"), None), ("ilk kare", s.get("kare"), None), ("yerleşim", s.get("yerlesim"), None)]
    for i, c in enumerate(s.get("cekimler") or [], 1):
        if not isinstance(c, dict):
            continue
        alanlar += [(f"çekim {i}", c.get("aksiyon"), i), (f"çekim {i} kamera", c.get("kamera"), i),
                    (f"çekim {i} kadraj", c.get("kadraj"), i), (f"çekim {i} tepki", c.get("tepki"), i)]
        r = c.get("replik")
        if isinstance(r, dict):
            alanlar.append((f"çekim {i} konuşma tonu", r.get("ton"), i))
        for d in c.get("degisim") or []:
            if isinstance(d, dict):
                alanlar += [(f"çekim {i} değişim ({d.get('ad')})", d.get(k), i) for k in ("durus", "hal")]
    for d in s.get("dunya") or []:
        if isinstance(d, dict):
            alanlar += [(f"başlangıç dünyası ({d.get('ad')})", d.get(k), None) for k in ("durus", "hal")]
    ses = s.get("ses") if isinstance(s.get("ses"), dict) else {}
    alanlar += [("ses", ses.get(k), None) for k in ("yakin", "orta", "uzak")]
    fb = s.get("flashback") if isinstance(s.get("flashback"), dict) else {}
    alanlar.append(("anı (flashback)", fb.get("tarif"), None))
    return [(a, str(m), i) for a, m, i in alanlar if isinstance(m, str) and m.strip()]


def _parca_metni(s, replik_kim=True):
    """Parçada kimin geçtiğini anlamak için: durum + kare + yerleşim + aksiyonlar (+ konuşanlar)."""
    cek = [c for c in s.get("cekimler") or [] if isinstance(c, dict)]
    return " ".join([str(s.get("durum") or ""), str(s.get("kare") or ""), str(s.get("yerlesim") or "")]
                    + [str(c.get("aksiyon") or "") + (" " + str((c.get("replik") or {}).get("kim") or "") if replik_kim and isinstance(c.get("replik"), dict) else "")
                       for c in cek])


def _bas_ad(np_):
    """'marble table' → 'table'; 'teapot and glasses' → ['teapot', 'glasses']."""
    sonuc = []
    for parca in re.split(r"\s+and\s+|,\s*", np_.strip()):
        k = parca.strip().split()
        if k and k[-1].lower() not in _NESNE_DEGIL and len(k[-1]) > 2:
            sonuc.append(k[-1].lower())
    return sonuc


def _ad_re(bas):
    kok = {bas, bas + "s", bas + "es"}
    if bas.endswith("es"):
        kok.add(bas[:-2])
    if bas.endswith("s"):
        kok.add(bas[:-1])
    return re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(kok, key=len, reverse=True)) + r")\b", re.I)


def _cumleler(metin):
    return [x.strip() for x in re.split(r"[.;]\s+|[.;]$|\n", metin or "") if x.strip()]


def _parca_sonu(plan, s):
    """Parçanın sonunda hâli değişmiş nesneler (devrik/kırık/düşmüş) ve yere düşmüş kişiler."""
    nesneler, yerdekiler = [], {}
    for c in s.get("cekimler") or []:
        a = str((c or {}).get("aksiyon") or "")
        for cumle in re.split(r"[.;]\s*", a):
            for rx in _NESNE_DEGISIM:
                for m in rx.finditer(cumle):
                    for b in _bas_ad(m.group(1)):
                        if b not in nesneler:
                            nesneler.append(b)
            for o in plan.get("oyuncular") or []:
                et = _ad(o)
                if not et or not _gecer(et, a):
                    continue
                for t in _takmalar(et, a):
                    if re.search(_adla(t) + r"\s+(?:\w+\s+)?(?:lies|lie|lying|falls?|fell|collapses?|crumples?|slumps?)\b", cumle) or \
                            re.search(r"\b(?:drops|knocks down|knocks out|floors|lays|sends)\s+" + _adla(t), cumle):
                        yerdekiler[et] = True
                    elif re.search(_adla(t) + r"\s+(?:\w+\s+)?(?:rises|gets up|stands up|jumps up|climbs to)\b", cumle):
                        yerdekiler[et] = False
            for b in list(nesneler):     # yerden alınan / düzeltilen nesne artık devrik değil
                if re.search(r"\b(?:picks up|sets|puts|lifts|rights|grabs|takes)\s+(?:\w+\s+){0,3}" + _ad_re(b).pattern, cumle, re.I):
                    nesneler.remove(b)
    return nesneler, [et for et, v in yerdekiler.items() if v]


_ICSEL = re.compile(r"\b(feels?|feeling|realizes?|realising|realizing|remembers?|thinks?|thinking|wonders?|decides?|"
                    r"knows?|understands?|bittersweet|nostalgic|deep down|inner|inwardly|secretly)\b", re.I)
_EL_YER = re.compile(r"\b(?:the|a|an|his|her|their|its)\s+(" + _W + r"(?:\s+" + _W + r"){0,3}?)\s+in\s+(?:his|her|their)\s+"
                     r"(left|right)?\s*hands?\b", re.I)
_EL_TUT = re.compile(r"\b(?:holding|holds|hugs?|hugging|clutch(?:es|ing)?|grips?|gripping|carries|carrying|cradles?|cradling)\s+"
                     r"(?:the|a|an|his|her|their)\s+(" + _W + r"(?:\s+" + _W + r"){0,3}?)(?=\s+(?:in|against|to|under|with|close|tight)\b|[.,;]|$)", re.I)
_EL_AL = re.compile(r"\b(?:takes?|taking|picks? up|picking up|grabs?|grabbing|scoops? up|scooping up|lifts?|lifting|catches|"
                    r"catching|pulls? out|pulling out|draws?)\s+(?:up\s+)?(?:the|a|an|his|her|their|some|a pinch of|a handful of)?\s*("
                    + _W + r"(?:\s+" + _W + r"){0,3}?)(?=\s|[.,;]|$)", re.I)
_EL_YERE = re.compile(r"\b(?:the|a|an|his|her|their|its)\s+(" + _W + r"(?:\s+" + _W + r"){0,3}?)\s+(?:drops?|falls?|rolls?|"
                      r"slips?|lands?|comes to rest|lies|bounces)\b", re.I)
_EL_KOY = re.compile(r"\b(?:places?|puts?|sets?|lays?|drops?|throws?|tosses?)\s+(?:the|a|an|his|her|their)\s+(" + _W
                     + r"(?:\s+" + _W + r"){0,3}?)\s+(?:on|onto|down|into|in front|aside|away|at)\b", re.I)
_EL_ALTINDA = re.compile(r"\b(?:the|a|an|his|her|their)\s+(" + _W + r"(?:\s+" + _W + r"){0,3}?)\s+(?:under|in)\s+(?:his|her|their)\s+"
                         r"(?:left |right )?(?:arm|arms|pocket|fist|palm|lap)\b", re.I)


_SABIT_SEY = {"frame", "doorframe", "door", "edge", "rail", "railing", "table", "bench", "wall", "handle", "counter", "desk",
              "chair", "seat", "window", "windowsill", "post", "pole", "tree", "car", "van", "gate", "fence", "banister", "hand",
              "arm", "shoulder", "wrist", "face", "head"}


def _el_esya(s, oyuncular):
    """El/eşya sürekliliği (bir parça içinde, durumdan başlayarak sırayla):
    - aynı kişinin aynı eşyası hem sol hem sağ elde yazılmış;
    - çekimde 'elinde / tutuyor / sarılıyor' denen eşya önce yerdeydi (alındığı gösterilmedi) ya da hiç alınmadı.
    Görünüşünde 'holding X' yazan kişinin X'i baştan elinde sayılır."""
    out = []
    hal = {}        # eşya → "el" | "yer"
    taraf = {}      # (kişi, eşya) → "left"/"right"
    for o in oyuncular:
        for m in re.finditer(r"\b(?:holding|holds|carries|carrying)\s+(?:a|an|the|his|her)\s+(" + _W + r"(?:\s+" + _W + r"){0,3}?)(?=[.,;]|$|\s+and\b)",
                             str(o.get("gorunus") or ""), re.I):
            for b in _bas_ad(m.group(1)):
                hal[b] = "el"
    parcalar = [(None, str(s.get("durum") or ""))] + [(i, str((c or {}).get("aksiyon") or "")) for i, c in enumerate(s.get("cekimler") or [], 1)]
    for i, metin in parcalar:
        for cumle in re.split(r"[.;]\s*|,\s+(?=then\b|and\b|while\b)", metin):
            kisiler = [_ad(o) for o in oyuncular if _ad(o) and any(re.search(_adla(t), cumle) for t in _takmalar(_ad(o), metin))]
            if i is None and re.search(r"\b(hands?|holding|holds|hugging|hugs|clutch\w*|grips?|gripping|under (?:his|her|their) arm)\b", cumle, re.I):
                for w in re.findall(r"[a-z]{3,}", cumle.lower()):   # durum: bu cümlede elde anılan her şey baştan elde
                    hal.setdefault(w, "el")
            # 1) önce yere düşenler / alınanlar (aynı cümlede 'drops ... and picks up' sırası korunur)
            olaylar = []
            for rx, tur in ((_EL_YERE, "yer"), (_EL_KOY, "yer"), (_EL_AL, "al"), (_EL_YER, "tut"), (_EL_TUT, "tut"), (_EL_ALTINDA, "al")):
                for m in rx.finditer(cumle):
                    for b in _bas_ad(m.group(1)):
                        olaylar.append((m.start(), tur, b, m.group(2).lower() if rx is _EL_YER and m.group(2) else None))
            for _, tur, b, yan in sorted(olaylar):
                if b in _SABIT_SEY:
                    continue         # kapı kasası, masa kenarı, korkuluk: tutulur ama taşınmaz
                if tur == "yer":
                    hal[b] = "yer"
                elif tur == "al":
                    hal[b] = "el"
                else:
                    if i is None:          # durum satırı: başlangıç gerçeği
                        hal[b] = "el"
                    elif hal.get(b) == "yer":
                        out.append((i, f"'{b}' daha önce yere düştü/bırakıldı ama burada elde tutuluyor; yerden alındığı gösterilmiyor.",
                                    f"Önce '{b}'nin yerden alındığı bir eylem yaz ya da yerde kalsın."))
                        hal[b] = "el"
                    elif b not in hal:
                        out.append((i, f"'{b}' elde tutuluyor ama ne zaman alındığı yazmıyor (başlangıç durumunda da elde değil).",
                                    f"Başlangıç durumuna '{b}' kimin hangi elinde olduğunu yaz ya da alındığını göster."))
                        hal[b] = "el"
                    if yan and len(kisiler) == 1:
                        anahtar = (kisiler[0], b)
                        if taraf.get(anahtar) and taraf[anahtar] != yan and not re.search(r"\b(switch|switches|passes|moves|shifts|transfers)\b", cumle, re.I):
                            out.append((i, f"{kisiler[0]}: '{b}' önce {('sol' if taraf[anahtar] == 'left' else 'sağ')} elde yazılmış, "
                                        f"burada {('sol' if yan == 'left' else 'sağ')} elde.", "Sol/sağ eli yalnız gerekiyorsa yaz ve hep aynı tut."))
                        taraf[anahtar] = yan
    return out


_ESYA_YERI = re.compile(r"\b(?:in|inside|from|under|tucked under|on)\s+(?:his|her|their)\s+(?:\w+\s+)?(?:pocket|hand|hands|"
                        r"arm|arms|lap|palm|fist|shoulder|belt|bag)\b|\b(?:holding|holds|carrying|carries|clutching)\s+(?:a|an|the|his|her)"
                        r"\s+(?!(?:\w+\s+){0,2}(?:rifle|gun|pistol|knife|sword|bat|baton|weapon)s?\b)", re.I)   # silah görünüşte kalabilir (kural 5)
# Eylem sayımı: hareket fiilleri (yalın). Durum (sits/stands/holds…), konuşma ve yüz ifadesi (smiles, nods, cries) sayılmaz.
_EYLEM_KOK = """walk run step hop jump land peck fly flap rise take lift pick grab scoop catch throw toss drop pour tip scatter
reach extend open close press push pull kick roll slip bounce fall turn look glance watch stare raise lower hug wrap kneel
crouch bend shake wipe cover touch pat stroke swing hit strike punch slap shove break shatter cut spill clutch squeeze
give pass place put lay move shift enter  come go approach rush dash chase follow spin wave point type tap
click climb stumble trip collapse lunge dive duck dodge grip release toss  rip tear fold unfold kiss lean step
straighten slam knock rub brush sweep tug yank flip lick bite chew drink eat sip""".split()
_ESLER = {"go": ["goes"], "do": ["does"]}


def _ucuncu(k):
    if k in _ESLER:
        return _ESLER[k]
    if re.search(r"(s|sh|ch|x|z|o)$", k):
        return [k + "es"]
    if re.search(r"[^aeiou]y$", k):
        return [k[:-1] + "ies"]
    return [k + "s"]


_EYLEM_FIIL = {f: k for k in _EYLEM_KOK for f in _ucuncu(k)}
_DURUM_FIIL = {"turns", "looks", "glances", "watches", "stares", "sits", "stands", "lies", "holds", "wears", "keeps", "remains", "stays", "is", "are", "has", "rests", "waits",
               "says", "speaks", "asks", "whispers", "shouts", "calls", "smiles", "nods", "frowns", "blinks", "sighs", "grins",
               "gasps", "winces", "cries", "weeps", "sobs", "perches", "hangs", "leans", "sits,", "breathes", "trembles"}
_BELIRLEYICI = {"the", "a", "an", "his", "her", "their", "its", "of", "with", "my", "your", "our", "these", "those", "this",
                "that", "two", "some", "slow", "quick", "small"}
_OZNE_ZAMIR = {"he", "she", "it", "they"}
_EDAT = {"to", "from", "at", "on", "in", "into", "onto", "toward", "towards", "over", "under", "behind", "beside", "by", "up",
         "down", "out", "off", "away", "back", "him", "her", "them", "closer", "forward", "while", "as", "when", "who", "that",
         "which", "around", "across", "through", "near", "against", "with"}


_GELECEK = re.compile(r"\b(will|yet to|is about to|are about to|later|soon|has not|hasn't|not yet|arrives? later)\b", re.I)


def eylem_sinirlari(uzun):
    """(ana özne, diğer özneler) için en çok hareket fiili. 2 sn → 1; 2.5–4.9 sn → 2 (eylem + devamı, ör. "rises and
    catches his wrist"); 5+ sn → 3. Bakış/dönüş (turns, looks, glances…) sayılmaz. Diğer özneler (sonuç) +1."""
    ana = 1 if uzun < 2.5 - 0.05 else 2 if uzun < 5 - 0.05 else 3
    return ana, ana + 1


def eylem_say(metin, adlar=()):
    """Aksiyondaki sonlu hareket fiillerini özneye göre sayar: [(özne, [fiiller])], ilk özne = ana özne.
    Özne: fiilden hemen önceki ad / zamir / 'the X' (araya -ly zarfı ya da 'then' girebilir); yoksa önceki özne sürer."""
    adlar = [a for a in adlar if a]
    metin = _TIRNAK.sub(" ", metin or "")
    for a in sorted(adlar, key=len, reverse=True):      # çok kelimeli adı tek simgeye indir
        metin = re.sub(_adla(a), a.replace(" ", "_"), metin)
    sonuc, sira = {}, []
    ozne = None
    for cumle in re.split(r"[.;:!?]\s*", metin):
        kelimeler = re.findall(r"[\w'’@-]+|,", cumle)
        for j, w in enumerate(kelimeler):
            lw = w.lower()
            if lw == "," or lw in _DURUM_FIIL and not (lw in ("sits", "stands") and j + 1 < len(kelimeler)
                                                         and kelimeler[j + 1].lower() in ("up", "down")):
                continue
            kok = _EYLEM_FIIL.get(lw)
            if lw in ("sits", "stands", "gets") and j + 1 < len(kelimeler) and kelimeler[j + 1].lower() in ("up", "down"):
                kok = lw
            if not kok:
                continue
            k = j - 1
            while k >= 0 and (kelimeler[k].lower().endswith("ly") or kelimeler[k].lower() in ("then", "also", "just")):
                k -= 1
            onceki = kelimeler[k].lower() if k >= 0 else ""
            if onceki in _BELIRLEYICI or onceki.endswith("'s") or onceki.endswith("’s"):
                continue                       # isim kullanımı ("the steps", "his looks")
            yeni = None
            if onceki == "who":                # "…at Ömer, who ducks" → özne Ömer
                k2 = k - 1 if k - 1 >= 0 and kelimeler[k - 1] != "," else k - 2
                if k2 >= 0:
                    yeni = kelimeler[k2].replace("_", " ")
            elif k >= 0 and onceki not in (",", "and", "or", "but") and onceki not in _EDAT:
                yeni = (ozne or onceki) if onceki in _OZNE_ZAMIR else kelimeler[k].replace("_", " ")
            if yeni:
                ozne = yeni
            if ozne is None:
                ad_ = next((x for x in kelimeler if x.replace("_", " ") in adlar), None)
                if not ad_:   # "The lead pigeon flutters up and lands" → ilk -s fiilinden önceki kelime
                    ad_ = next((kelimeler[x - 1] for x in range(1, len(kelimeler)) if kelimeler[x].lower().endswith("s")
                                and kelimeler[x - 1].lower() not in _BELIRLEYICI and kelimeler[x - 1] != ","), "?")
                ozne = ad_.replace("_", " ")
            if ozne not in sonuc:
                sonuc[ozne] = []
                sira.append(ozne)
            sonuc[ozne].append(lw)
    return [(o, sonuc[o]) for o in sira]


def olay_denetle(plan, senaryo):
    """Senaryo olay eşlemesi (kesin): her çekimde 'olay' no; her olay en az bir çekimde; sıra geri gitmez; senaryodaki
    her replik planda aynen var. Bulgu biçimi mantik_denetle ile aynı."""
    out = []
    olaylar = (senaryo or {}).get("olaylar") if isinstance(senaryo, dict) else None
    if not olaylar:
        return out
    sahneler = [s for s in plan.get("sahneler") or [] if isinstance(s, dict)]

    def ekle(n, sorun, oneri, kural="olay"):
        sid = sahneler[n].get("id") if 0 <= n < len(sahneler) else None
        m_ = re.match(r"çekim (\d+)", sorun)
        x = {"sahne": n, "sahne_id": sid, "tur": "kural", "kural": kural, "sorun": sorun, "oneri": oneri, "onarim": "model",
             "cekim": int(m_.group(1)) if m_ else None}
        if x not in out:
            out.append(x)
    gorulen, son = {}, 0
    for n, s in enumerate(sahneler):
        for i, c in enumerate(s.get("cekimler") or [], 1):
            o = _olay_no(c.get("olay"))
            if o is None or o > len(olaylar):
                ekle(n, f"çekim {i}: hangi hikâye olayını gösterdiği yazılmamış.", "Çekime senaryodaki olay numarasını yaz.")
                continue
            gorulen.setdefault(o, (n, i))
            if o < son:
                ekle(n, f"çekim {i}: {o}. olay, {son}. olaydan sonra gösteriliyor; hikâyenin sırası bozuluyor.",
                     "Olayları senaryodaki sırayla göster.")
            son = max(son, o)
    for k, metin in enumerate(olaylar, 1):
        if k not in gorulen:
            ekle(-1, f"Senaryonun {k}. olayı planda yok: \"{str(metin)[:90]}…\"",
                 "Bu olayı gösteren çekim ekle; yer açmak için süs eylemlerini at (olay atılamaz).")
    replikler = [_sade_replik((c.get("replik") or {}).get("metin")) for s in sahneler for c in s.get("cekimler") or []
                 if isinstance(c.get("replik"), dict)]
    for k, metin in enumerate(olaylar, 1):
        for m in re.finditer(r"[\"“]([^\"”]{2,})[\"”]", str(metin)):
            if not any(_sade_replik(m.group(1)) == r_ or _sade_replik(m.group(1)) in r_ for r_ in replikler if r_):
                ekle(-1, f"Senaryonun {k}. olayındaki konuşma planda yok: \"{m.group(1)}\"",
                     "Bu konuşmayı aynen bir çekime koy.")
    return out


def _sade_replik(x):
    return re.sub(r"[^\wçğıöşü ]", "", str(x or "").lower().replace("i̇", "i")).strip()


# ---------------- dünya defteri (faz 8): süreklilik VERİ, kodla yürütülür ----------------
# mekanlar[].noktalar [{id, tarif}] + yakin [[id, id]]; parça 1 ve yeni mekândaki parça "dunya" (başlangıç hâli);
# her çekim "degisim" (çekimin SONUNDA değişen). dunya_yurut hâli çekim çekim yürütür, kesin çelişkileri bulur;
# dunya_uygula her parçanın "durum"unu bu hâlden ŞABLONLA yazar (model yazmaz → olumsuz/sayı/gelecek zaman sızamaz).
UZAK_SN = 4.0      # yakın sayılmayan iki nokta arası tek çekimde ancak ≥ 4 sn'lik çekimde (yürüyüş çekimin işi)
_DURUS_SIFAT = {"seated", "parked", "slumped", "motionless", "upright", "crouched", "sprawled", "still", "frozen", "alone",
                "unconscious", "open", "closed", "empty-handed"}
_YER_EDATI = re.compile(r"(?i)(at|by|on|in|inside|beside|behind|near|next to|under|against|along|across|outside|in front of|"
                        r"between|above|below|over|onto|into|around|among|through|on top of)\b")


def _k(ad):
    return re.sub(r"^(the|a|an)\s+", "", re.sub(r"\s+", " ", str(ad or "")).strip().lower())


def dunya_var(plan):
    """Plan dünya defterli mi (herhangi bir parçada 'dunya' listesi)? Değilse eski (düz yazı) yol."""
    return any(isinstance(s, dict) and isinstance(s.get("dunya"), list) and s["dunya"] for s in (plan or {}).get("sahneler") or [])


def _mekan_bul(plan, ad):
    return next((m for m in plan.get("mekanlar") or [] if isinstance(m, dict)
                 and str(m.get("ad") or "").strip() == str(ad or "").strip()), None)


def _nokta_haritasi(m):
    nok, yak = {}, set()
    for x in (m or {}).get("noktalar") or []:
        if isinstance(x, dict) and not _bos(x.get("id")):
            nok[str(x["id"]).strip()] = str(x.get("tarif") or "").strip()
    for p in (m or {}).get("yakin") or []:
        if isinstance(p, (list, tuple)) and len(p) == 2:
            yak.add(frozenset((str(p[0]).strip(), str(p[1]).strip())))
    return nok, yak


def _anilir(ad, metin):
    """Kişi bu metinde adıyla geçiyor mu ('Masked man A, B and C' B'yi de sayar; 'the woman' ↔ 'The woman')."""
    if not ad or not metin:
        return False
    if re.search(r"(?<![\w@])" + re.escape(ad) + r"(?!\w)", metin, re.I):
        return True
    on, _, son = ad.rpartition(" ")
    if on and re.fullmatch(r"[A-Z]", son):
        return re.search(re.escape(on) + r"\s+(?:[A-Z]\s*(?:,|and|&)\s*)*" + son + r"\b", metin) is not None
    return False


def _goster(ad, bas=False):
    ad = str(ad or "").strip()
    if ad and not ad.startswith("@") and not re.match(r"(?i)(the|a|an|his|her|their)\b", ad) and "'" not in ad \
            and "’" not in ad and not ad[:1].isupper():
        ad = "the " + ad
    return (ad[:1].upper() + ad[1:]) if bas else ad


def _ve(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


_EDAT_BAS = re.compile(r"(?i)^(in front of|next to|on top of|at|by|on|in|inside|beside|behind|near|under|against|along|across|"
                       r"outside|between|above|below|over|onto|into|around|among|through)\s+")
_KES = re.compile(r",|\s+(?:in|on|at|by|beside|behind|near|under|along|across|between|inside|outside|above|below|among|"
                  r"next to|in front of|against|with|from|down)\s+", re.I)


def _kisa_ifade(tarif, kisa=""):
    """Durum cümlesindeki KISA yer: 'at the round marble table in the middle of the terrace, screen-centre' → 'at the
    round marble table' (tam tarif istemin PLACE / Key spots satırında). noktalar[].kisa verilmişse o ad kullanılır."""
    tarif = str(tarif or "").strip().rstrip(".")
    m = _EDAT_BAS.match(tarif)
    edat = m.group(1).lower() if m else "at"
    kisa = str(kisa or "").strip().rstrip(".")
    if kisa:
        return kisa if _EDAT_BAS.match(kisa) else f"{edat} {kisa}"
    govde = tarif[m.end():] if m else tarif
    k = _KES.search(govde, 1)
    govde = (govde[:k.start()] if k else govde).strip()
    return f"{edat} {govde}" if govde else ""


def _nokta_kisa(m):
    return {str(x["id"]).strip(): _kisa_ifade(x.get("tarif"), x.get("kisa")) for x in (m or {}).get("noktalar") or []
            if isinstance(x, dict) and not _bos(x.get("id"))}


def _bas_isim(ifade):
    g = _EDAT_BAS.sub("", str(ifade or "")).strip()
    g = re.split(r"\s+of\s+", g)[0].split()
    return g[-1].lower() if g else ""


def _cogul(d):
    w = d.split()
    if not w:
        return d
    f = w[0]
    f = {"is": "are", "has": "have"}.get(f.lower(), f[:-2] if re.search(r"(ch|sh|ss|x)es$", f) else f[:-1] if f.endswith("s")
                                       and not f.endswith("ss") else f)
    return " ".join([f] + w[1:])


def _fiil(e, cogul=False):
    d = str(e.get("durus") or "").strip().rstrip(".")
    cogul = cogul or e["tur"] == "grup"
    if not d:
        return "are" if cogul else "is"
    if d.split()[0].lower().endswith("ing") or d.split()[0].lower() in _DURUS_SIFAT:
        return ("are " if cogul else "is ") + d
    return _cogul(d) if cogul and e["tur"] != "grup" else d


def _yer_ek(e, d, nok):
    yer = nok.get(e.get("yer")) if e.get("yer") else ""
    if not yer:
        return ""
    bas = _bas_isim(yer)
    return "" if bas and re.search(rf"\b{re.escape(bas)}", d, re.I) else " " + yer   # "sits on the bench" + "on the bench" → tek


def _sahipli(ad, sahip):
    """'Omer's tea glass' Omer'in elindeyse 'his tea glass' (cinsiyet biliniyorsa; bilinmiyorsa ad kalır)."""
    z = sahip.get("zamir")
    m = re.match(re.escape(str(sahip["ad"])) + r"['’]s\s+(.+)$", str(ad))
    if z and m:
        return f"{z} {m.group(1)}"
    return _goster(ad)


def _durum_cumlesi(e, hal, nok):
    """'Omer sits at the round marble table, screen-right, facing Lara, holding his tea glass.'"""
    d = _fiil(e)
    cumle = f"{_goster(e['ad'], True)} {d}" + _yer_ek(e, d, nok)
    for h in re.split(r",\s*", str(e.get("hal") or "").strip().rstrip(".")):
        if h and h.lower() not in cumle.lower():
            cumle += ", " + h
    tut = [_sahipli(hal[i]["ad"], e) for i in e.get("elinde") or [] if i in hal and not hal[i].get("cikti")]
    if tut:
        cumle += ", holding " + _ve(tut)
    return cumle + "."


def _durum_metni(hal, nok):
    sira = {"kisi": 0, "grup": 1, "tasit": 2}
    gor = [e for e in hal.values() if not e.get("cikti") and not (e["tur"] == "esya" and e.get("tutan"))]
    out = [_durum_cumlesi(e, hal, nok) for e in sorted((e for e in gor if e["tur"] != "esya"), key=lambda e: sira.get(e["tur"], 3))]
    # aynı yerde aynı hâldeki eşyalar tek cümle: "Omer's tea glass and Lara's tea glass stand on the tabletop at the table."
    gruplar = {}
    for e in (e for e in gor if e["tur"] == "esya"):
        gruplar.setdefault((e.get("yer"), str(e.get("durus") or ""), str(e.get("hal") or "")), []).append(e)
    for (yer, durus, hal_), es in gruplar.items():
        if len(es) == 1:
            out.append(_durum_cumlesi(es[0], hal, nok))
            continue
        d = _fiil(es[0], cogul=True)
        adlar = [_goster(x["ad"]) for x in es]
        cumle = adlar[0][:1].upper() + _ve(adlar)[1:] + " " + d + _yer_ek(es[0], d, nok)
        for h in re.split(r",\s*", hal_.strip().rstrip(".")):
            if h and h.lower() not in cumle.lower():
                cumle += ", " + h
        out.append(cumle + ".")
    return " ".join(out)


def anahtar(ad):
    """Dünya hâlinde varlık anahtarı (KARARLI ad; zincir kullanır): 'The Woman' → 'woman'. Eski ad: _k."""
    return _k(ad)


def hal_metni(hal, noktalar):
    """Bir dünya hâlinden (dunya_yurut → parcalar[n]["bas"|"son"|"cekimler"][i]) koddan durum satırı (KARARLI ad; zincir
    kullanır). noktalar: dunya_yurut'un parcalar[n]["nok"] haritası {id: kısa yer öbeği} ya da mekânın noktalar listesi.
    Eski ad: _durum_metni."""
    if isinstance(noktalar, list):
        noktalar = _nokta_kisa({"noktalar": noktalar})
    return _durum_metni(hal, noktalar or {})


def dunya_yurut(plan):
    """Dünya defterini çekim çekim yürütür. → {"parcalar": [{"bas": hâl, "cekimler": [hâl (çekim sonu)…], "son": hâl,
    "nok": {id: tarif}}], "sorunlar": [(parça 0'dan, çekim|None, tur, sorun, öneri, kural)]}. Hâl: {anahtar: varlık}."""
    sahneler = [s for s in plan.get("sahneler") or [] if isinstance(s, dict)]
    okey = {}
    for o in plan.get("oyuncular") or []:
        if isinstance(o, dict) and _ad(o):
            okey[_k(_ad(o))] = _ad(o)
            if not _bos(o.get("ad")):
                okey.setdefault(_k(o["ad"]), _ad(o))
    zamir = {}      # yalnız cinsiyet biliniyorsa zamir; bilinmiyorsa ad tekrar edilir (yanlış zamir = yanlış kişi)
    for o in plan.get("oyuncular") or []:
        if isinstance(o, dict) and _ad(o):
            z = {"erkek": "his", "kadın": "her", "kadin": "her"}.get(str(o.get("cinsiyet") or "").strip().lower())
            if z:
                zamir[_k(_ad(o))] = z
    sorun, parcalar = [], []

    def ekle(n, i, tur, metin, oneri, kural=28):
        x = (n, i, tur, (f"çekim {i}: " if i else "") + metin, oneri, kural)
        if x not in sorun:
            sorun.append(x)

    def yeni_varlik(ad, tur):
        k = _k(ad)
        tur = tur or ("kisi" if k in okey else "esya")
        return {"ad": okey.get(k, ad) if tur == "kisi" else ad, "tur": tur, "yer": None, "durus": "", "hal": "", "elinde": [],
                "tutan": None, "cikti": False, "zamir": zamir.get(k) if tur == "kisi" else None}

    def yakin_mi(a, b, yak):
        return a == b or frozenset((a, b)) in yak

    hal, nok, yak = {}, {}, set()
    for n, s in enumerate(sahneler):
        yeni_mekan = n == 0 or str(s.get("mekan") or "") != str(sahneler[n - 1].get("mekan") or "")
        m = _mekan_bul(plan, s.get("mekan"))
        nok, yak = _nokta_haritasi(m)
        kor = False          # yeni mekânda dunya yok → bu parçada varlık denetimleri susar (zincirleme sahte alarm olmasın)
        if yeni_mekan:
            if not nok:
                ekle(n, None, "teknik", f"'{s.get('mekan') or '?'}' mekânının noktaları (kim nerede durabilir) yazılmamış.",
                     "Mekâna 3-8 nokta ve yakın nokta çiftlerini ekle.")
            liste = s.get("dunya") if isinstance(s.get("dunya"), list) else []
            if not liste:
                ekle(n, None, "teknik", "Parça yeni bir mekânda başlıyor ama başlangıç dünyası (kim/ne nerede) yazılmamış.",
                     "Bu parçaya kişilerin, taşıtların ve eşyaların ilk yerlerini yaz.")
                kor = True
            hal = {}
            for e in liste:
                k = _k(e.get("ad"))
                if not k:
                    continue
                if k in hal:
                    ekle(n, None, "teknik", f"başlangıç dünyasında '{e['ad']}' iki kez yazılmış.", "Birini sil.")
                    continue
                v = yeni_varlik(e["ad"], e.get("tur"))
                if v["tur"] == "kisi" and k not in okey:
                    ekle(n, None, "kural", f"başlangıç dünyasındaki '{e['ad']}' oyuncu listesinde yok.",
                         "Kişiyi oyunculara ekle ya da adını oyuncu listesindeki gibi yaz.", 4)
                v.update({a: e[a] for a in ("yer", "durus", "hal") if e.get(a)})
                hal[k] = v
            for e in liste:
                k = _k(e.get("ad"))
                for x in e.get("elinde") or []:
                    i_ = _k(x)
                    if not i_ or i_ == k:
                        continue
                    if i_ not in hal:
                        hal[i_] = yeni_varlik(x, "esya")
                    if hal[i_].get("tutan") and hal[i_]["tutan"] != k:
                        ekle(n, None, "mantik", f"'{x}' başlangıçta iki kişinin elinde.", "Eşyayı tek kişiye ver.")
                        continue
                    hal[i_].update(tutan=k, yer=None)
                    if i_ not in hal[k]["elinde"]:
                        hal[k]["elinde"].append(i_)
            for k, v in hal.items():
                if v.get("tutan"):
                    continue
                if not v.get("yer"):
                    ekle(n, None, "teknik", f"başlangıç dünyasında '{v['ad']}' nerede belli değil.", "Mekânın noktalarından birini yaz.")
                elif nok and v["yer"] not in nok:
                    ekle(n, None, "teknik", f"'{v['ad']}' için yazılan yer ('{v['yer']}') mekânın noktalarında yok.",
                         f"Şu noktalardan birini yaz: {', '.join(nok)}.")
        bas = copy.deepcopy(hal)
        anlar = []
        cek = [c for c in s.get("cekimler") or [] if isinstance(c, dict)]
        for i, c in enumerate(cek, 1):
            try:
                uzun = float(c.get("son")) - float(c.get("bas"))
            except (TypeError, ValueError):
                uzun = 0.0
            once = copy.deepcopy(hal)
            r = c.get("replik") if isinstance(c.get("replik"), dict) else {}
            metin = " ".join([str(c.get("aksiyon") or ""), str(c.get("tepki") or "")])
            deg = [d for d in c.get("degisim") or [] if isinstance(d, dict) and _k(d.get("ad"))]
            girenler = {_k(d["ad"]) for d in deg if d.get("girer")}
            # sahnede olmayan kişi çekimde
            if not kor:
                for et in sorted(set(okey.values())):
                    k = _k(et)
                    v = hal.get(k)
                    if _anilir(et, str(c.get("aksiyon") or "")) and (v is None or v.get("cikti")) and k not in girenler:
                        ekle(n, i, "kural", f"{et} bu çekimde var ama o anda sahnede değil (girişi gösterilmedi ya da çıkmıştı).",
                             f"{et} için bu çekimde ya da önce bir giriş (girer) yaz, ya da çekimden çıkar.")
            # 1) giriş / çıkış / yer / duruş / hâl
            for d in deg:
                k = _k(d["ad"])
                v = hal.get(k)
                if d.get("girer"):
                    if v is None:
                        v = hal[k] = yeni_varlik(d["ad"], d.get("tur"))
                        if v["tur"] == "kisi" and k not in okey:
                            ekle(n, i, "kural", f"giren '{d['ad']}' oyuncu listesinde yok.", "Kişiyi oyunculara ekle.", 4)
                    v["cikti"] = False
                    if d.get("yer"):
                        if nok and d["yer"] not in nok:
                            ekle(n, i, "teknik", f"'{v['ad']}' için yazılan yer ('{d['yer']}') mekânın noktalarında yok.",
                                 f"Şu noktalardan birini yaz: {', '.join(nok)}.")
                        if v.get("tutan") and v["tutan"] in hal:
                            hal[v["tutan"]]["elinde"] = [x for x in hal[v["tutan"]]["elinde"] if x != k]
                        v.update(yer=d["yer"], tutan=None)
                elif v is None or v.get("cikti"):
                    if not kor:
                        ekle(n, i, "kural", f"'{d['ad']}' değişiyor ama o anda sahnede yok.",
                             "Önce sahneye girdiğini (girer) yaz ya da adı dünyadaki gibi yaz.")
                    continue
                elif d.get("yer") and d["yer"] != v.get("yer"):
                    yeni = d["yer"]
                    eski = v.get("yer") or (hal.get(v["tutan"], {}).get("yer") if v.get("tutan") else None)
                    if nok and yeni not in nok:
                        ekle(n, i, "teknik", f"'{v['ad']}' için yazılan yer ('{yeni}') mekânın noktalarında yok.",
                             f"Şu noktalardan birini yaz: {', '.join(nok)}.")
                    elif eski and not yakin_mi(eski, yeni, yak) and uzun + 0.05 < UZAK_SN:
                        ekle(n, i, "mantik", f"{_goster(v['ad'])} {uzun:g} sn'de '{eski}' noktasından '{yeni}' noktasına geçiyor; bu iki yer "
                             "yakın değil, model aradaki yolu atlar.", f"Yürüyüşe en az {UZAK_SN:g} sn ver, araya bir çekim koy ya da iki "
                             "noktayı mekânda yakın yap.")
                    if v.get("tutan") and v["tutan"] in hal:
                        hal[v["tutan"]]["elinde"] = [x for x in hal[v["tutan"]]["elinde"] if x != k]
                    v.update(yer=yeni, tutan=None)
                    if v["tur"] == "kisi" and "durus" not in d:
                        v["durus"] = "stands"
                for a in ("durus", "hal"):
                    if a in d:
                        v[a] = d[a]
                if d.get("cikar"):
                    v["cikti"] = True
                    for x in v.get("elinde") or []:
                        if x in hal:
                            hal[x]["cikti"] = True
            # 2) eller
            for d in deg:
                if not isinstance(d.get("elinde"), list):
                    continue
                k = _k(d["ad"])
                v = hal.get(k)
                if v is None or (v.get("cikti") and not d.get("cikar")):
                    continue
                if v["tur"] not in ("kisi", "grup"):
                    ekle(n, i, "teknik", f"'{v['ad']}' bir kişi değil; eli olamaz.", "Eşyayı tutan kişinin değişimine yaz.")
                    continue
                yeni = []
                for x in d["elinde"]:
                    i_ = _k(x)
                    if i_ and i_ != k and i_ not in yeni:
                        yeni.append(i_)
                for x in [x for x in v["elinde"] if x not in yeni]:
                    e = hal.get(x)
                    if e and e.get("tutan") == k:
                        e.update(tutan=None, yer=v.get("yer"))
                        if not any(_k(d2["ad"]) == x and "durus" in d2 for d2 in deg):
                            e["durus"] = "lies"
                for x in [x for x in yeni if x not in v["elinde"]]:
                    e = hal.get(x)
                    if e is None or e.get("cikti"):
                        if x in girenler and e is not None:
                            pass
                        else:
                            ad_ = next((y for y in d["elinde"] if _k(y) == x), x)
                            ekle(n, i, "kural", f"{_goster(v['ad'])} '{ad_}' tutuyor ama bu eşya o anda sahnede yok.",
                                 "Eşyayı başlangıç dünyasına ekle ya da çıkarıldığı çekimde giriş (girer) olarak yaz.")
                            yeni.remove(x)
                            continue
                    if e.get("tutan") and e["tutan"] != k:
                        q = hal.get(e["tutan"])
                        if q and not _anilir(q["ad"], metin):
                            ekle(n, i, "mantik", f"'{e['ad']}' {_goster(q['ad'])} kişisinin elindeyken {_goster(v['ad'])} kişisine geçiyor "
                                 f"ama çekimde {_goster(q['ad'])} görünmüyor.", "Elden ele geçişi çekimde göster (iki kişiyi de adıyla yaz).")
                        if q:
                            q["elinde"] = [y for y in q["elinde"] if y != x]
                    elif e.get("yer") and x not in girenler:
                        yerler = {y for y in (v.get("yer"), (once.get(k) or {}).get("yer")) if y}
                        if yerler and not any(yakin_mi(y, e["yer"], yak) for y in yerler):
                            ekle(n, i, "mantik", f"{_goster(v['ad'])} '{e['ad']}' eşyasını alıyor ama eşya uzakta ('{e['yer']}' noktasında).",
                                 "Önce eşyanın yanına gittiğini göster ya da eşyayı kişinin yakınına koy.")
                    e.update(tutan=k, yer=None)
                v["elinde"] = yeni
            # girer ama yeri yok
            for d in deg:
                v = hal.get(_k(d["ad"]))
                if d.get("girer") and v and not v.get("yer") and not v.get("tutan") and not v.get("cikti"):
                    ekle(n, i, "teknik", f"giren '{d['ad']}' nerede belli değil.", "Girişte bir nokta (yer) yaz.")
            # değişen kişi çekimde adıyla geçmeli
            for d in deg:
                v = hal.get(_k(d["ad"]))
                if v and v["tur"] == "kisi" and not _anilir(v["ad"], metin + " " + str(r.get("kim") or "")):
                    ekle(n, i, "mantik", f"{v['ad']} bu çekimin sonunda değişiyor (yer/duruş/el) ama çekimde adı geçmiyor; model "
                         "değişimi çizmez.", f"Çekimde {v['ad']} kişisinin ne yaptığını yaz ya da değişimi doğru çekime taşı.")
            # konuşan sahnede mi
            kim = str(r.get("kim") or "").strip()
            if kim and not _bos(r.get("metin")) and not kor:
                k = _k(kim)
                if not any((x.get(k) and not x[k].get("cikti")) for x in (once, hal)):
                    ekle(n, i, "kural", f"konuşan {kim} o anda sahnede değil.", "Konuşanı sahneye sok ya da konuşmayı başka kişiye ver.", 13)
            anlar.append(copy.deepcopy(hal))
        parcalar.append({"bas": bas, "cekimler": anlar, "son": copy.deepcopy(hal), "nok": _nokta_kisa(m)})
        # parça sınırı (zincir son kareden): son çekim yakın olamaz, o anda sahnedeki herkes son çekimde adıyla
        if n + 1 < len(sahneler) and cek and str(sahneler[n + 1].get("mekan") or "") == str(s.get("mekan") or ""):
            son = cek[-1]
            yakin = bool(_YAKIN.search(str(son.get("kadraj") or "")))
            if yakin:
                ekle(n, len(cek), "kural", "parçanın son çekimi yakın plan; sonraki parça bu çekimin son karesinden başlar ve o "
                     "karede yalnız bir yüz olur.", "Son çekimi herkesin göründüğü orta/geniş plan yap; yakın planı bir önceki "
                     "çekime al.", 26)
            son_metin = " ".join([str(son.get("aksiyon") or ""), str(son.get("tepki") or ""),
                                  str((son.get("replik") or {}).get("kim") or "") if isinstance(son.get("replik"), dict) else ""])
            degisenler = {_k(d.get("ad")) for c in cek for d in c.get("degisim") or [] if isinstance(d, dict)}
            for k, v in hal.items():
                if v["tur"] != "kisi" or v.get("cikti") or _anilir(v["ad"], son_metin):
                    continue
                if not yakin and k not in degisenler:
                    continue        # parça boyunca yerinden oynamadı, son çekim orta/geniş: karede
                ekle(n, len(cek), "kural", f"sonraki parça {v['ad']} ile başlıyor ama bu parçanın son çekiminde {v['ad']} yok; son "
                     "karede olmayan kişi sonraki parçada yoktan çıkar.", f"Son çekimde {v['ad']} da kadrajda olsun (adıyla).", 26)
    return {"parcalar": parcalar, "sorunlar": sorun}


def dunya_uygula(plan):
    """Dünya defterli planda her parçanın 'durum'unu (başlangıç hâli) koddan yazar; 'yerlesim' boşalır (tek kaynak durum).
    Planı yerinde değiştirir ve döndürür. Dünyasız planda hiçbir şey yapmaz."""
    if not dunya_var(plan):
        return plan
    y = dunya_yurut(plan)
    sahneler = [s for s in plan.get("sahneler") or [] if isinstance(s, dict)]
    for s, p in zip(sahneler, y["parcalar"]):
        s["durum"] = _durum_metni(p["bas"], p["nok"])
        s["yerlesim"] = ""
    return plan


def dunya_metni(plan, n, an="bas"):
    """Zincir/kalite kontrolü için: parça n'nin (0'dan) hâli, kodla yazılmış İngilizce durum satırı.
    an = "bas" (ilk kare), "son" (son kare = sonraki parçanın başı) ya da çekim no (1'den; o çekimin sonu).
    Dünyasız (eski) planda: "bas" → planın durum metni, "son" → sonraki parçanın durumu (yoksa "")."""
    sahneler = [s for s in plan.get("sahneler") or [] if isinstance(s, dict)]
    if not (0 <= n < len(sahneler)):
        return ""
    if not dunya_var(plan):
        if an == "bas":
            return str(sahneler[n].get("durum") or "")
        return str(sahneler[n + 1].get("durum") or "") if an == "son" and n + 1 < len(sahneler) else ""
    p = dunya_yurut(plan)["parcalar"][n]
    if an == "bas":
        return _durum_metni(p["bas"], p["nok"])
    if an == "son":
        return _durum_metni(p["son"], p["nok"])
    try:
        return _durum_metni(p["cekimler"][int(an) - 1], p["nok"])
    except (TypeError, ValueError, IndexError):
        return ""


def _dunya_sorunlari(plan, ekle):
    """mantik_denetle için: dünya yürütmesinin kesin bulguları + durumun koddan yazılmış hâlden sapması (kodla onarılır)
    + görünüşte dünyadaki bir eşya (kural 20)."""
    y = dunya_yurut(plan)
    for n, i, tur, sorun, oneri, kural in y["sorunlar"]:
        ekle(n, tur, sorun, oneri, kural)
    sahneler = [s for s in plan.get("sahneler") or [] if isinstance(s, dict)]
    for n, (s, p) in enumerate(zip(sahneler, y["parcalar"])):
        if re.sub(r"\s+", " ", str(s.get("durum") or "")).strip() != _durum_metni(p["bas"], p["nok"]):
            ekle(n, "teknik", "Başlangıç durumu dünya defterinden yeniden yazılmalı (elle değişmiş ya da eski).",
                 "Kontrol adımı durumu kendisi yazar.", None, "kod")
    esyalar = {}
    for p in y["parcalar"]:
        for hal in [p["bas"]] + p["cekimler"]:
            for v in hal.values():
                if v["tur"] == "esya":
                    bas_ad = re.split(r"\s+of\s+", str(v["ad"]))[0].split()
                    b = re.sub(r"[^\w-]", "", bas_ad[-1].lower()) if bas_ad else ""
                    if len(b) > 2:
                        esyalar[b] = v["ad"]
    # hâl (hal) eldekini anlatmaz: "tea glass in his left hand" elinde boşalınca da kalır → durumda hem elde hem masada
    for n, s in enumerate(sahneler):
        for i, d_ in [(None, d) for d in s.get("dunya") or []] + [(i, d) for i, c in enumerate(s.get("cekimler") or [], 1)
                                                                    for d in (c.get("degisim") or [] if isinstance(c, dict) else [])]:
            h = str((d_ or {}).get("hal") or "") if isinstance(d_, dict) else ""
            for ad in set(esyalar.values()):
                oz = re.split(r"\s+of\s+", re.sub(r"(?i)^(the|a|an|his|her|their|\S+['’]s)\s+", "", str(ad)))[0].strip()
                if h and len(oz) > 3 and re.search(rf"\b{re.escape(oz)}(e?s)?\b", h, re.I):
                    ekle(n, "mantik", (f"çekim {i}: " if i else "") + f"'{d_.get('ad')}' hâlinde izlenen eşya ('{oz}') yazılmış; eşya "
                         "elden bırakılınca hâl eskisi gibi kalır ve durum çelişir.", "Eldekini yalnız 'elinde' listesine yaz; "
                         "hâle yalnız duruş/yön/görünür durum yaz.", 28)
                    break
    for o in plan.get("oyuncular") or []:
        g = str((o or {}).get("gorunus") or "")
        for b, ad in esyalar.items():
            if re.search(rf"\b{re.escape(b)}s?\b", g, re.I):
                ekle(-1, "mantik", f"{_ad(o)} kişisinin görünüşünde '{ad}' var; eşya dünyada ayrı izleniyor (elde/yerde), "
                     "görünüşte kalırsa hep elde çizilir.", "Görünüşe yalnız beden ve kıyafet yaz; eşyayı başlangıç dünyasında "
                     "kişinin eline ('elinde') koy.", 20)
                break
    # mekân noktaları: yakın çiftleri bilinen noktalar mı, tarifler İngilizce/olumlu mu
    adlar = _adlar(plan)
    for m in plan.get("mekanlar") or []:
        if not isinstance(m, dict):
            continue
        nok, yak = _nokta_haritasi(m)
        for c in yak:
            bilinmez = [x for x in c if x not in nok]
            if bilinmez and nok:
                ekle(-1, "teknik", f"mekân '{m.get('ad')}': yakın çiftinde bilinmeyen nokta ('{bilinmez[0]}').", "Noktaların id'lerini kullan.")
        for id_, tarif in nok.items():
            sade = _sade(tarif, adlar)
            mm = _OLUMSUZ.search(sade) or _TR_KELIME.search(sade)
            if mm:
                ekle(-1, "kural", f"mekân '{m.get('ad')}' noktası '{id_}' tarifinde '{mm.group(0)}' var (İngilizce ve olumlu olmalı).",
                     "Noktayı İngilizce, yalnız orada olanla tarif et.", 6)
            kisi = [_ad(o) for o in plan.get("oyuncular") or [] if isinstance(o, dict) and _ad(o) and _anilir(_ad(o), tarif)]
            if kisi:
                ekle(-1, "kural", f"mekân '{m.get('ad')}' noktası '{id_}' tarifinde kişi var ({', '.join(kisi)}).",
                     "Nokta yalnız yeri tarif eder; kişi dünyada.", 12)


def mantik_denetle(plan):
    """Planı FILM_KURALLARI'na göre tarar (LLM'siz, anında, kesin). Bulgu listesi döner; boşsa plan yerel kapıdan geçer."""
    out = []
    sahneler = [s for s in plan.get("sahneler") or [] if isinstance(s, dict)]
    oyuncular = [o for o in plan.get("oyuncular") or [] if isinstance(o, dict)]
    adlar = _adlar(plan)
    mekanlar = {str(m.get("ad") or "").strip(): m for m in plan.get("mekanlar") or [] if isinstance(m, dict)}
    dv = dunya_var(plan)          # dünya defterli plan: süreklilik VERİDEN kesin denetlenir, düz yazı regex'leri kapalı

    def ekle(n, tur, sorun, oneri, kural=None, onarim="model"):
        sid = sahneler[n].get("id") if 0 <= n < len(sahneler) else None
        m_ = re.match(r"çekim (\d+)", sorun)
        x = {"sahne": n, "sahne_id": sid, "tur": tur, "kural": kural, "sorun": sorun, "oneri": oneri, "onarim": onarim,
             "cekim": int(m_.group(1)) if m_ else None}
        if x not in out:
            out.append(x)

    # ---- genel: oyuncu listesi ----
    gorulen = {}
    for o in oyuncular:
        for k in ("etiket", "ad"):
            v = o.get(k)
            if not _bos(v):
                v = str(v).strip().lower()
                if gorulen.get((k, v)):
                    ekle(-1, "teknik", f"'{o.get(k)}' adı iki ayrı kişide kullanılmış; model ikisini karıştırır.",
                         "Her kişiye ayrı bir ad/etiket ver.")
                gorulen[(k, v)] = True
        g = str(o.get("gorunus") or "")
        if g.strip():
            m = _OLUMSUZ.search(_sade(g, adlar))
            if m:
                ekle(-1, "teknik", f"{_ad(o)} kişisinin görünüşünde olumsuz ifade var ('{m.group(0)}'); model o şeyi çizer.",
                     "Görünüşte yalnız kişide OLANI yaz (ör. 'sakalsız' yerine 'temiz tıraşlı').", 6)
            gruplar = {_SAC_GRUP[m.group(1).lower()] for m in _SAC.finditer(g) if m.group(1).lower() in _SAC_GRUP}
            boy = {m.group(1).lower() for m in _SAC.finditer(g) if m.group(1).lower() in ("short", "long")}
            if len(gruplar) > 1 or len(boy) > 1:
                ekle(-1, "teknik", f"{_ad(o)} kişisinin saç tarifi kendi içinde çelişiyor.", "Saçı tek bir renk ve boyla tarif et.")
            if re.search(r"\bclean[- ]shaven\b", g, re.I) and re.search(r"\b(beard|bearded|mustache|moustache|stubble)\b", g, re.I):
                ekle(-1, "teknik", f"{_ad(o)}: hem 'temiz tıraşlı' hem 'sakal/bıyık' yazılmış.", "Birini seç.")
            m = _TR_KELIME.search(_sade(g, adlar))
            if m:
                ekle(-1, "teknik", f"{_ad(o)} kişisinin görünüşü İngilizce olmalı; Türkçe kelime var ('{m.group(0)}').",
                     "Görünüşü İngilizce yaz.")
            m = None if dv else _ESYA_YERI.search(g)
            if m:
                ekle(-1, "mantik", f"{_ad(o)} kişisinin görünüşünde bir eşyanın yeri yazılmış ('{m.group(0)}'); eşya hikâyede "
                     "yer değiştirince görünüşle çelişir.", "Görünüşe yalnız kıyafet ve beden yaz; eşyanın nerede olduğunu "
                     "parçanın başlangıç durumuna yaz.", 20)
        if not any(_gecer(_ad(o), _parca_metni(s)) for s in sahneler):
            ekle(-1, "kural", f"'{o.get('ad') or _ad(o)}' oyuncu listesinde var ama hiçbir parçada görünmüyor.",
                 "Listeden çıkar (ya da bir parçaya koy).", 5, "kod")
    for ad, liste in (("mekân", plan.get("mekanlar")), ("eşya", plan.get("esyalar"))):
        for x in liste or []:
            if isinstance(x, dict):
                m = _TR_KELIME.search(_sade(x.get("tarif_en") or "", adlar))
                if m:
                    ekle(-1, "teknik", f"{ad} '{x.get('ad')}' İngilizce tarifinde Türkçe kelime var ('{m.group(0)}').", "İngilizce yaz.")
                m = _OLUMSUZ.search(_sade(x.get("tarif_en") or "", adlar))
                if m:
                    ekle(-1, "kural", f"{ad} '{x.get('ad')}' tarifinde olumsuz ifade var ('{m.group(0)}').",
                         "Yalnız orada OLANI yaz.", 6)
                if ad == "mekân":
                    kisi = [_ad(o) for o in oyuncular if _ad(o) and _gecer(_ad(o), x.get("tarif_en") or "")]
                    if kisi:
                        ekle(-1, "kural", f"mekân '{x.get('ad')}' tarifinde kişi var ({', '.join(kisi)}); mekân her parçada "
                             "aynen gider, kişi orada sabit kalır.", "Mekân tarifine yalnız yeri yaz; kişilerin yeri "
                             "parçanın başlangıç durumuna.", 12)
    if _TR_KELIME.search(_sade(plan.get("muzik") or "", adlar)):
        ekle(-1, "teknik", "Müzik tarifi İngilizce olmalı.", "Müzik tarifini İngilizce yaz.")

    # silah sahipleri: görünüşünde silah olan kişi → silahları
    silahli = {}
    for o in oyuncular:
        s_ = {m.group(1).lower() for m in _SILAH.finditer(str(o.get("gorunus") or ""))}
        if s_ and _ad(o):
            silahli[_ad(o)] = s_
    etiketler = {_ad(o) for o in oyuncular if _ad(o)}
    harfli = {}     # 'Masked man' → {'A', 'B', 'C'}
    for et in etiketler:
        on, _, son = et.rpartition(" ")
        if on and re.fullmatch(r"[A-Z]", son):
            harfli.setdefault(on, set()).add(son)

    if dv:
        _dunya_sorunlari(plan, ekle)
    onceki_sonu = None
    for n, s in enumerate(sahneler):
        cekimler = [c for c in s.get("cekimler") or [] if isinstance(c, dict)]
        metin = _parca_metni(s)
        metin_kisisiz = _parca_metni(s, replik_kim=False)
        sure = s.get("sure")
        # ---- kural 2: durum ----
        if n and _bos(s.get("durum")) and not dv:
            ekle(n, "kural", "Parçanın başlangıç durumu (durum) yazılmamış; model önceki parçada değişenleri unutur.",
                 "Kim nerede, hangi duruşta, hangi eşya devrik/kırık/yerde — tek tek yaz.", 2)
        # ---- teknik: boş / yer tutucu ----
        if not cekimler:
            ekle(n, "teknik", "Parçada hiç çekim yok.", "Parçayı numaralı çekimlere böl.")
        if mekanlar and str(s.get("mekan") or "").strip() not in mekanlar:
            ekle(n, "teknik", f"Parçanın mekânı ('{s.get('mekan') or 'boş'}') mekân listesinde yok.",
                 "Mekân listesindeki adlardan birini yaz.")
        for i, c in enumerate(cekimler, 1):
            if _bos(c.get("aksiyon")):
                ekle(n, "teknik", f"çekim {i}: ne olduğu yazılmamış.", "Çekimde ne olduğunu yaz.")
            r = c.get("replik")
            if isinstance(r, dict) and not _bos(r.get("metin")) and _bos(r.get("kim")):
                ekle(n, "teknik", f"çekim {i}: konuşmayı kimin yaptığı yazılmamış.", "Konuşanı yaz.")
        for ad, m_, _i in _en_alanlar(s):
            if _YER_TUTUCU.search(m_):
                ekle(n, "teknik", f"{ad}: doldurulmamış bir yer kalmış ('{_YER_TUTUCU.search(m_).group(0).strip()}').",
                     "O kısmı gerçek tarifle doldur.")
        # ---- teknik: süre ve çekim zamanları ----
        try:
            sure = float(sure)
        except (TypeError, ValueError):
            sure = None
        if sure is None or not (MOTOR_SURE[0] <= sure <= MOTOR_SURE[1]):
            ekle(n, "teknik", f"Parça süresi ({s.get('sure')} sn) video modelinin sınırının ({MOTOR_SURE[0]}–{MOTOR_SURE[1]} sn) dışında.",
                 f"Parçayı {MOTOR_SURE[0]}–{MOTOR_SURE[1]} sn yap.", None,
                 "kod" if sure is not None and sure < MOTOR_SURE[0] else "model")
        try:
            zam = [(float(c.get("bas")), float(c.get("son"))) for c in cekimler]
        except (TypeError, ValueError):
            zam = None
        if cekimler and (zam is None or abs(zam[0][0]) > 0.05 or any(b >= e for b, e in zam)
                         or any(abs(zam[k][0] - zam[k - 1][1]) > 0.05 for k in range(1, len(zam)))
                         or (sure is not None and abs(zam[-1][1] - sure) > 0.05)):
            ekle(n, "teknik", "Çekim zamanları parçayı baştan sona boşluksuz kaplamıyor.", "Zamanları 0'dan parça sonuna art arda diz.",
                 None, "kod")
        # ---- kural 6, 7, YASAK, Türkçe: İngilizce alanlar ----
        for ad, ham, _i in _en_alanlar(s):
            sade = _sade(ham, adlar)
            m = _OLUMSUZ.search(sade)
            if m and "kadraj" not in ad:
                ekle(n, "kural", f"{ad}: olumsuz ifade '{m.group(0)}' — model bunu yok sayıp nesneyi çizer.",
                     "Yalnız karede OLANI yaz (ör. 'boş teras' yerine 'devrik sandalyeler, yerde yatan iki adam').", 6)
            m = _SAYI.search(sade)
            if m:
                ekle(n, "kural", f"{ad}: sayı ile kişi tarifi '{m.group(0)}' — model fazladan kişi ekler.",
                     "Her figüre ad ver (Maskeli A, B, C) ve her çekimde nerede olduğunu yaz.", 7)
            m = _TR_KELIME.search(sade)
            if m:
                ekle(n, "teknik", f"{ad}: İngilizce olması gereken yerde Türkçe kelime var ('{m.group(0)}').",
                     "Bu kısmı İngilizce yaz (yalnız konuşmalar Türkçe kalır).")
            m = YASAK.search(ham)
            if m:
                ekle(n, "teknik", f"{ad}: görüntüyü plastikleştiren kelime ('{m.group(0).strip(' ,')}').", "Bu kelimeyi sil.", None, "kod")
        # ---- kural 1: durum yalnız İLK KAREDEKİ gerçeği yazar (gelecek / henüz gelmemiş kişi = model onu çizer) ----
        m = _GELECEK.search(str(s.get("durum") or ""))
        if m:
            ekle(n, "kural", f"Başlangıç durumunda ilk karede olmayan bir şey anlatılıyor ('{m.group(0)}'); model adı geçen "
                 "kişiyi/şeyi ilk kareye koyar.", "Durumdan çıkar; kişi sonra gelecekse yalnız geldiği çekimde yaz.", 1)
        # ---- kural 10: süre bütçesi (çekim ≥ 2 sn, konuşmalı ≥ 2.5 sn, en çok floor(süre/2.5) çekim, kısa aksiyon) ----
        if sure is not None and len(cekimler) > cekim_butcesi(sure):
            ekle(n, "kural", f"Parça {sure:g} sn ama {len(cekimler)} çekim var; en çok {cekim_butcesi(sure)} çekim (her biri en az "
                 f"{CEKIM_EN_AZ:g} sn) sığar.", f"En önemli {cekim_butcesi(sure)} eylemi tut, süsü at; sıkıştırma.", 10)
        for i, c in enumerate(cekimler, 1):
            try:
                uzun = float(c.get("son")) - float(c.get("bas"))
            except (TypeError, ValueError):
                continue
            konusma = isinstance(c.get("replik"), dict) and not _bos(c["replik"].get("metin"))
            if uzun + 0.05 < CEKIM_EN_AZ and not konusma:
                ekle(n, "kural", f"çekim {i}: {uzun:g} sn — bir eylemin görünmesi için en az {CEKIM_EN_AZ:g} sn gerekir.",
                     "Bu çekimi komşusuyla birleştir ya da çıkar.", 10)
            k = len(str(c.get("aksiyon") or "").split())
            sinir_ek = 10 if i == len(cekimler) and n < len(sahneler) - 1 else 0   # son çekim herkesin son yerini de söyler (kural 26)
            if k > KELIME_TABAN + KELIME_SN * max(uzun, 0) + sinir_ek:
                ekle(n, "kural", f"çekim {i}: {uzun:g} sn'lik çekime {k} kelimelik iş yazılmış; model hepsini yapamaz.",
                     "Tek görünür eyleme indir (en çok ~25 kelime).", 10)
            m = _ICSEL.search(_sade(str(c.get("aksiyon") or ""), adlar) + " " + _sade(str(c.get("tepki") or ""), adlar))
            if m:
                ekle(n, "kural", f"çekim {i}: görünmeyen bir iç duygu/düşünce yazılmış ('{m.group(0)}'); kamera bunu çekemez.",
                     "Görünür bir harekete çevir (ör. 'gözleri dolar, başını eğer').", 11)
        # ---- çekim başına eylem sayısı (özne başına sonlu fiil; kaba ama kesin) ----
        for i, c in enumerate(cekimler, 1):
            try:
                uzun = float(c.get("son")) - float(c.get("bas"))
            except (TypeError, ValueError):
                continue
            ana, diger = eylem_sinirlari(uzun)
            sayim = eylem_say(str(c.get("aksiyon") or ""), adlar)
            for k, (ozne, fiiller) in enumerate(sayim):
                sinir = ana if k == 0 else diger
                if len(fiiller) > sinir:
                    ekle(n, "kural", f"çekim {i}: {uzun:g} sn'de '{ozne}' {len(fiiller)} ayrı iş yapıyor ({', '.join(fiiller)}); "
                         f"bu süreye en çok {sinir} sığar.", f"'{ozne}' için tek eylem bırak (olayı taşıyanı); gerisini at.", 6)
        # ---- el / eşya: hangi elde, alınmadan tutulan eşya ----
        for i, sorun, oneri in ([] if dv else _el_esya(s, oyuncular)):
            ekle(n, "mantik", (f"çekim {i}: " if i else "") + sorun, oneri, 8)
        # ---- kural 8, 10 ----
        for i, c in enumerate(cekimler, 1):
            a = str(c.get("aksiyon") or "")
            if not dv and _SILAH.search(a) and not (_AKIBET if _ATESLI.search(a) else _AKIBET_EL).search(a):
                ekle(n, "kural", f"çekim {i}: silah/eşya var ama ne olduğu yazılmamış.", "Kullanılıyor mu, düşüyor mu, nereye — yaz.", 8)
            if len(_EYLEM_AYRAC.findall(a)) >= (5 if i == len(cekimler) and n < len(sahneler) - 1 else 3):   # sınır çekimi: durum listesi
                ekle(n, "kural", f"çekim {i}: tek çekimde çok fazla eylem.", "Her çekime tek fiziksel eylem; gerekirse çekimi böl.", 10)
        # ---- kural 5: listede olmayan kişi ----
        for et in sorted(set(re.findall(r"@\w+", metin))):
            if et not in etiketler:
                ekle(n, "kural", f"'{et}' bu parçada geçiyor ama oyuncu listesinde yok.", "Kişiyi oyunculara ekle ya da çıkar.", 5)
        for on, harfler in harfli.items():
            for m in re.finditer(re.escape(on) + r"\s+([A-Z](?:\s*(?:,|and|&)\s*[A-Z]\b)*)(?!\w)", metin):
                for h in re.findall(r"[A-Z]", m.group(1)):
                    if h not in harfler:
                        ekle(n, "kural", f"'{on} {h}' bu parçada geçiyor ama oyuncu listesinde yok.",
                             "Kişiyi oyunculara ekle ya da çıkar.", 5)
        konusanlar = []
        for i, c in enumerate(cekimler, 1):
            r = c.get("replik") if isinstance(c.get("replik"), dict) else None
            if not r or _bos(r.get("metin")):
                continue
            kim = str(r.get("kim") or "").strip()
            sahip = next((_ad(o) for o in oyuncular if kim and (kim in (_ad(o), str(o.get("ad") or "").strip()))), None)
            if kim and not sahip:
                ekle(n, "kural", f"çekim {i}: konuşan '{kim}' oyuncu listesinde yok.", "Konuşanı oyuncu listesindeki adıyla yaz.", 5)
            elif sahip and not _gecer(sahip, metin_kisisiz):
                ekle(n, "kural", f"çekim {i}: '{kim}' konuşuyor ama bu parçada görünmüyor (durumda/çekimlerde adı yok).",
                     "Konuşanın parçada nerede olduğunu yaz.", 13)
            if sahip and sahip not in konusanlar:
                konusanlar.append(sahip)
            # ---- kural 13: konuşan yüzü ----
            try:
                uzun = float(c.get("son")) - float(c.get("bas"))
            except (TypeError, ValueError):
                uzun = None
            kelime = len(str(r.get("metin")).split())
            gerek = max(REPLIK_EN_AZ, round(kelime / KONUSMA_HIZI, 1))
            if uzun is not None and uzun + 0.05 < gerek:
                ekle(n, "kural", f"çekim {i}: konuşma {uzun:g} sn'ye sığmıyor ({kelime} kelime en az {gerek:g} sn ister; yüz en az 2 sn görünmeli).",
                     f"Çekimi en az {gerek:g} sn yap.", 13, "kod")
            if r.get("ekranda") is True and sahip and yuz_kapali(_konusan(plan, sahip)):
                ekle(n, "teknik", f"çekim {i}: {sahip} yüzü kapalı ama konuşması ekranda yazılmış; dudak eşleme yüz bulamaz.",
                     "Konuşma maske arkasından ses olarak işaretlenir.", 13, "kod")
            if not ekranda_mi(plan, c):        # ekran dışı / maske arkası ses: kural 13 DİNLEYENİN yüzüne
                if not _dinleyen(plan, c, sahip or kim):
                    ekle(n, "kural", f"çekim {i}: {kim} yüzü görünmeden konuşuyor ama çekimde yüzü görünen bir dinleyen yok.",
                         "Konuşmayı duyan kişiyi çekime koy (adıyla, orta/yakın planda yüzü görünür).", 13)
                elif _GENIS.search(str(c.get("kadraj") or "")):
                    ekle(n, "kural", f"çekim {i}: yüzü görünmeyen konuşma geniş planda — dinleyenin yüzü çok küçük kalır.",
                         "Çekimi dinleyenin yüzünü gösteren orta/yakın plan yap.", 13)
            elif _YUZ_YOK.search(_baskasi_sil(" ".join([str(c.get("kadraj") or ""), str(c.get("kamera") or ""), str(c.get("aksiyon") or "")]),
                                              str((c.get("replik") or {}).get("kim") or ""), adlar)):
                ekle(n, "kural", f"çekim {i}: konuşanın yüzü görünmeyecek bir kadraj (arkadan/sırtı dönük).",
                     "Kadrajı konuşanın yüzü görünecek şekilde değiştir ya da konuşmayı ekran dışı ses yap (ekranda: false).", 13)
            elif _GENIS.search(str(c.get("kadraj") or "")):
                ekle(n, "kural", f"çekim {i}: konuşma geniş planda — yüz çok küçük kalır, dudaklar okunmaz.",
                     "Konuşma çekimini orta plan ya da yakın plan yap.", 13)
            if _REPLIK_TIRNAK.search(str(r.get("metin"))) or _EMOJI.search(str(r.get("metin"))):
                ekle(n, "teknik", f"çekim {i}: konuşma metninde tırnak ya da emoji var.", "Tırnak ve emojiyi sil.", None, "kod")
            if _TR_KELIME.search(str(r.get("ton") or "")):
                pass   # _en_alanlar zaten yakalar
        if len(konusanlar) > 2:
            ekle(n, "kural", f"Bu parçada {len(konusanlar)} kişi konuşuyor; en çok 2 kişi konuşabilir.",
                 "Konuşmaları azalt ya da başka parçaya taşı.", 13)
        # ---- kural 11: yer + duruş (parçanın ilk çekimi ve yakın planlar, kişi geçiyorsa) ----
        for i, c in enumerate(cekimler, 1):
            a = str(c.get("aksiyon") or "")
            yakin = re.search(r"close", str(c.get("kadraj") or ""), re.I)
            if (i == 1 or yakin) and a and any(_gecer(_ad(o), a) for o in oyuncular):
                if not _DURUS.search(a) or not _YER.search(a):
                    ekle(n, "kural", f"çekim {i}: kişinin nerede ve nasıl durduğu yazmıyor (ayakta/oturuyor/çömelmiş… ve nerede).",
                         "Ör. 'terasta, mermer masada oturuyor' / 'ara sokakta ayakta, arkasında taş duvar'.", 11)
        # ---- silah sahibi çelişkisi ----
        for ad, ham, _i in [] if dv else [("başlangıç durumu", str(s.get("durum") or ""), None)] + \
                [(f"çekim {i}", str(c.get("aksiyon") or ""), i) for i, c in enumerate(cekimler, 1)]:
            for cumle in re.split(r"[.;,]\s*", ham):
                sahipler = [et for et in silahli if any(re.search(_adla(t), cumle) for t in _takmalar(et, ham))]
                if len(sahipler) != 1:
                    continue
                for m in re.finditer(r"\b(?:his|her|their|holding (?:a|an|the)|holds (?:a|an|the)|with (?:a|an|the|his|her))\s+(?:\w+\s+)?"
                                     r"(rifle|gun|pistol|knife|sword|bat|baton)s?\b", cumle, re.I):
                    if m.group(1).lower() not in silahli[sahipler[0]]:
                        ekle(n, "kural", f"{ad}: {sahipler[0]} '{m.group(1)}' tutuyor ama görünüşünde "
                             f"'{', '.join(sorted(silahli[sahipler[0]]))}' yazıyor.", "Silahı görünüşteki ile aynı yap.", 8)
        # ---- kural 12: yeni mekân eski mekânı anmaz ----
        if n:
            eski, yeni = str(sahneler[n - 1].get("mekan") or "").strip(), str(s.get("mekan") or "").strip()
            if eski and yeni and eski != yeni:
                me, my = mekanlar.get(eski) or {}, mekanlar.get(yeni) or {}
                yeni_soz = {x.lower().rstrip("s") for x in _MEKAN_RE.findall(str(my.get("tarif_en") or "") + " " + yeni)}
                eski_soz = {x.lower().rstrip("s") for x in _MEKAN_RE.findall(str(me.get("tarif_en") or ""))} - yeni_soz
                kendi = " ".join(a for a in [s.get("durum"), s.get("kare"), s.get("yerlesim")] if isinstance(a, str)) + " " + \
                    " ".join(str(c.get("aksiyon") or "") for c in cekimler)
                bulunan = sorted({m.group(1).lower() for m in _MEKAN_RE.finditer(_sade(kendi, adlar)) if m.group(1).lower().rstrip("s") in eski_soz}
                                 | ({eski.lower()} if re.search(_adla(eski), kendi, re.I) else set()))
                if bulunan:
                    ekle(n, "kural", f"Parça yeni mekânda ({yeni}) ama metinde eski mekân geçiyor ({', '.join(bulunan)}); "
                         "model kişileri oraya geri ışınlar.", f"Yalnız {yeni} mekânını tarif et.", 12)
        # ---- süreklilik: önceki parçanın sonu ↔ bu parçanın durumu (aynı mekân) ----
        if n and onceki_sonu and not dv and str(sahneler[n - 1].get("mekan") or "") == str(s.get("mekan") or ""):
            nesneler, yerdekiler = onceki_sonu
            durum = str(s.get("durum") or "")
            for b in nesneler:
                rx = _ad_re(b)
                gecen = [c_ for c_ in _cumleler(durum) if rx.search(c_)]
                if not gecen and durum:
                    ekle(n, "kural", f"Önceki parçanın sonunda '{b}' devrildi/kırıldı/düştü ama bu parçanın başlangıç durumunda yazmıyor.",
                         f"Başlangıç durumuna '{b}' nesnesinin şimdiki hâlini (devrik/kırık/yerde) yaz.", 2)
                elif any(re.search(rx.pattern + r"\W+(?:\w+\W+){0,4}?" + _SAGLAM.pattern, c_, re.I) or
                         re.search(_SAGLAM.pattern + r"\W+(?:\w+\W+){0,2}?" + rx.pattern, c_, re.I) for c_ in gecen):
                    ekle(n, "mantik", f"Süreklilik: önceki parçada '{b}' devrildi/kırıldı ama bu parçada yine sağlam/dik yazılmış.",
                         f"'{b}' bu parçada da devrik/kırık kalmalı.", 2)
            for et in yerdekiler:
                gecen = [c_ for c_ in _cumleler(durum) if any(re.search(_adla(t), c_) for t in _takmalar(et, durum))]
                if not gecen and durum:
                    ekle(n, "kural", f"Önceki parçanın sonunda {et} yere düştü ama bu parçanın başlangıç durumunda yazmıyor.",
                         f"Başlangıç durumuna {et} kişisinin nerede ve nasıl yattığını yaz.", 2)
                elif any(_AYAKTA.search(c_) and not _YERDE.search(c_) for c_ in gecen):
                    ekle(n, "mantik", f"Süreklilik: {et} önceki parçanın sonunda yerdeydi ama bu parçada ayakta yazılmış.",
                         f"{et} bu parçaya yerde başlamalı (ya da önceki parçada kalktığı gösterilmeli).", 2)
        onceki_sonu = _parca_sonu(plan, s)
    if dv:
        return out          # parça sınırı + parça içi yer: dünya yürütmesi (_dunya_sorunlari) yaptı
    for n in range(len(sahneler) - 1):
        for tur, sorun, oneri, kural in _sinir_sorunlari(sahneler[n], sahneler[n + 1], oyuncular):
            ekle(n, tur, sorun, oneri, kural)
    for n, s in enumerate(sahneler):
        for i, sorun, oneri in _ic_yer_sorunlari(s, oyuncular):
            ekle(n, "mantik", f"çekim {i}: {sorun}", oneri, 27)
    return out


# ---- parça İÇİ yer değiştirme (kural 27): kişi bir yerden ötekine görünmeden geçemez ----
# Yer kümeleri: aynı kümedeki iki tarif aynı yer sayılır (masa = sandalye = fincan…); emin olunmayan yer adı yok sayılır.
_YER_KUME = {
    "masa": "table tables desk chair chairs seat bench laptop cup cups teapot tray tabletop",
    "kapi": "door doorway doorframe threshold entrance exit gate",
    "sokak": "curb street road kerb van car pavement sidewalk",
    "pencere": "window windowsill",
    "tezgah": "counter bar till",
    "sokak_ici": "alley alleyway",
}
_YER_KUME = {w: k for k, v in _YER_KUME.items() for w in v.split()}
_YER_EDAT = re.compile(r"\b(at|by|beside|next to|in front of|near|in|on|inside|into|onto|through|across from|on the edge of)\s+"
                       r"(?:the|a|an|his|her|their|its)\s+((?:[\w-]+\s+){0,2}[\w-]+)\b", re.I)
_HAREKET = re.compile(r"\b(walk|walks|walking|walked|run|runs|running|step|steps|stepping|cross|crosses|crossing|move|moves|"
                      r"moving|enter|enters|entering|exit|exits|exiting|leave|leaves|leaving|come|comes|coming|go|goes|going|"
                      r"approach|approaches|approaching|rush|rushes|rushing|hurr(?:y|ies|ying)|stride|strides|striding|back|"
                      r"backs|backing|retreat|retreats|retreating|follow|follows|following|head|heads|heading|climb|climbs|"
                      r"jump|jumps|leap|leaps|lunge|lunges|lunging|dash|dashes|dashing|crawl|crawls|stagger|staggers|"
                      r"drive|drives|driving|pull up|pulls up|arrive|arrives|arriving|join|joins|return|returns|reach|reaches|"
                      r"carried|dragged|drags|drag|pulls? (?:\w+ ){0,2}(?:toward|towards|to|into|out))\b", re.I)


def _ic_yer_sorunlari(s, oyuncular):
    """Aynı kişinin ardışık anılışlarında yer kümesi değişiyor ve arada (yeni anılış dahil) o kişinin cümlesinde hareket
    fiili yoksa → (çekim no, sorun, öneri). Yer: kişi adından sonraki ilk 'edat + yer adı' (cümlede ad yoksa önceki)."""
    out = []
    adlar = [_ad(o) for o in oyuncular if _ad(o)]
    if not adlar:
        return out
    parcalar = [(0, str(s.get("durum") or ""))] + [
        (i, " ".join([str((c or {}).get("aksiyon") or ""), str((c or {}).get("tepki") or "")]))
        for i, c in enumerate(s.get("cekimler") or [], 1)]
    son = {}          # ad → (çekim, küme, yer sözcüğü)
    hareket = {}      # ad → son hareket ettiği çekim no
    for i, metin in parcalar:
        for cumle in re.split(r"[.;]\s*", _TIRNAK.sub(" ", metin)):
            if not cumle.strip():
                continue
            anis = []
            for ad in adlar:
                for t_ in _takmalar(ad, metin):
                    for m in re.finditer(_adla(t_), cumle):
                        anis.append((m.start(), m.end(), ad))
            if not anis:
                continue
            anis.sort()
            # hareket: cümlede hareket fiili varsa cümledeki herkese değil, fiilden önceki en yakın kişiye (yoksa ilk kişiye)
            for hm in _HAREKET.finditer(cumle):
                once = [a for a in anis if a[0] < hm.start()]
                kim = (once[-1] if once else anis[0])[2]
                hareket[kim] = i
            yerler = []
            for ym in _YER_EDAT.finditer(cumle):
                soz = next((w for w in ym.group(2).lower().split() if w in _YER_KUME or w.rstrip("s") in _YER_KUME), None)
                if not soz:
                    continue
                kume = _YER_KUME.get(soz) or _YER_KUME.get(soz.rstrip("s"))
                once = [a for a in anis if a[1] <= ym.start()]
                if once:
                    arada = cumle[once[-1][1]:ym.start()]
                    # araya başka özne + fiil ("…looks at Lara while behind her a van stops at the curb") girerse yer onun değil
                    if (len(arada.split()) > 10 or re.search(r"\b(while|as|whereas|when|behind (?:him|her|them)|toward|towards|facing|"
                                                                 r"looks? at|glances? at|stares? at|watch(?:es)?|calls? to)\b", arada, re.I)
                            or re.search(r"\b(?:a|an|the)\s+[\w-]+(?:\s+[\w-]+)?\s+[\w-]+s\b", arada, re.I)):
                        continue
                    kim = once[-1][2]
                elif not cumle[:ym.start()].strip():      # "In the open doorway, Deniz stands…" (yer cümle başında)
                    kim = anis[0][2]
                else:
                    continue
                if kim not in [y[0] for y in yerler]:
                    yerler.append((kim, kume, soz))
            for kim, kume, soz in yerler:
                if kim in son and son[kim][1] != kume and hareket.get(kim, -1) <= son[kim][0] and i > 0:
                    out.append((i, f"{kim} önce '{son[kim][2]}' yanındaydı, burada '{soz}' yanında; arada yürüdüğü/geçtiği "
                                f"hiçbir çekimde görünmüyor.", f"{kim}'in oraya gidişini bir çekimin eylemi yap ya da yerinde kalsın."))
                son[kim] = (i, kume, soz)
    return out


_YAKIN = re.compile(r"\b(close-?up|extreme close|insert|macro|ECU|CU)\b", re.I)
_YER_EL = re.compile(r"\b(hands?|palms?|fists?|holding|holds|grips?|clutch\w*|hugs?|hugging|carries|carrying|cupped|arms?|lap|"
                     r"knee|knees|pocket)\b", re.I)
_YER_YER = re.compile(r"\b(ground|gravel|floor|grass|lawn|path|pavement|cobblestones?|lies|lying|rests? on the|rolls?|rolling|"
                      r"kicks?|kicked|drops?|dropped|falls?|fallen|lands?|feet|foot)\b", re.I)


_YON_SOZ = {"right", "left", "side", "screen", "background", "foreground", "front", "back", "middle", "center", "centre",
            "edge", "corner", "end", "top", "bottom", "way", "moment", "time"}
_DOKME = {"seed", "water", "blood", "sand", "leave", "leaf", "feather", "crumb", "glas", "shard", "tear", "coin"}


def _yer_turu(cumle, ad):
    """Eşyanın bu cümlede nerede olduğu (kaba): 'el' | 'yer' | None. Eşya adına en yakın ipucu kazanır."""
    m = next((x for x in re.finditer(r"\b" + re.escape(ad) + r"s?\b", cumle, re.I)
              if not re.search(r"\b(from|out of|into|inside)\s+(the|a|an|his|her|their)\s+(\w+\s+){0,2}$", cumle[:x.start()], re.I)), None)
    if not m or ad.lower().rstrip("s") in _DOKME:
        return None     # "seed from the pouch spills" → kesenin yeri değil; dökme madde (tohum, su) eşya değil
    # önce eşyadan SONRA gelen ipucu (aynı virgül arası, ≤ 45 harf: "the pouch in his left hand"), yoksa ÖNCESİ (aynı virgül
    # arası: "kicks the ball"); virgülü aşan ipucu başka şeyindir ("…gravel path, the beige pouch in his hand").
    sonra = re.split(r"[,;]", cumle[m.end():])[0][:45]
    once = re.split(r"[,;]", cumle[:m.start()])[-1][-45:]
    en = None
    for parca, ters in ((sonra, False), (once, True)):
        for rx, tur in ((_YER_EL, "el"), (_YER_YER, "yer")):
            for x in rx.finditer(parca):
                d = (len(parca) - x.end()) if ters else x.start()
                if en is None or d < en[0]:
                    en = (d, tur)
        if en:
            break
    return en[1] if en else None


def _sinir_sorunlari(s, sonraki, oyuncular):
    """Parça sınırı (zincir: parça N+1, parça N'nin SON KARESİNDEN başlar):
    A) N+1'in durumunda geçen herkes N'nin son çekiminde (aksiyon/tepki) ya da — son çekim geniş/orta ise — N'nin
       durumunda; B) son parça dışında son çekim yakın plan olamaz; C) N+1 durumundaki eşyanın el/yer hâli N'de son
       anıldığı hâlle uyuşur. Farklı mekâna geçişte zincir zaten yeni kareden başlar → denetlenmez."""
    out = []
    if str(s.get("mekan") or "") != str(sonraki.get("mekan") or ""):
        return out
    cek = [c for c in s.get("cekimler") or [] if isinstance(c, dict)]
    if not cek:
        return out
    son = cek[-1]
    i = len(cek)
    yakin = bool(_YAKIN.search(str(son.get("kadraj") or "")))
    if yakin:
        out.append(("kural", f"çekim {i}: parçanın son çekimi yakın plan; sonraki parça bu çekimin son karesinden başlar ve o "
                    "karede yalnız bir yüz olur.", "Son çekimi herkesin göründüğü orta/geniş plan yap; yakın planı bir önceki "
                    "çekime al.", 26))
    son_metin = " ".join([str(son.get("aksiyon") or ""), str(son.get("tepki") or ""),
                          str((son.get("replik") or {}).get("kim") or "") if isinstance(son.get("replik"), dict) else ""])
    durum2 = str(sonraki.get("durum") or "")
    for o in oyuncular:
        ad = _ad(o)
        if not ad or not _gecer(ad, durum2):
            continue
        if _gecer(ad, son_metin):
            continue
        if not yakin and _gecer(ad, str(s.get("durum") or "")) and not any(_gecer(ad, str(c.get("aksiyon") or "")) for c in cek[:-1]):
            continue      # durumdaki yerinden hiç oynamadı ve son çekim geniş/orta
        out.append(("kural", f"çekim {i}: sonraki parça {ad} ile başlıyor ama bu parçanın son çekiminde {ad} yok; son karede "
                    f"olmayan kişi sonraki parçada yoktan çıkar.", f"Son çekimde {ad} da kadrajda olsun ve son yeri/duruşu yazılsın.", 26))
    # C) eşya el/yer hâli
    metinler = [str(s.get("durum") or "")] + [" ".join([str(c.get("aksiyon") or ""), str(c.get("tepki") or "")]) for c in cek]
    # yalnız taşınabilir eşyalar: iki parçanın metninde elde tutulan / alınan / düşen / bırakılan olarak geçenler
    tum = " ".join(metinler + [durum2] + [" ".join([str(c.get("aksiyon") or ""), str(c.get("tepki") or "")])
                                         for c in sonraki.get("cekimler") or [] if isinstance(c, dict)])
    adaylar = set()
    for rx in (_EL_AL, _EL_TUT, _EL_YER, _EL_YERE, _EL_KOY, _EL_ALTINDA):
        for m in rx.finditer(tum):
            adaylar.update(b for b in _bas_ad(m.group(1)) if b not in _NESNE_DEGIL and b not in _YON_SOZ)

    def kisiler(c_):
        return {_ad(o) for o in oyuncular if _ad(o) and _gecer(_ad(o), c_)}
    for b in sorted(adaylar):
        yeni_c = next((c_ for c_ in _cumleler(durum2) if _yer_turu(c_, b)), None)
        if not yeni_c:
            continue
        yeni = _yer_turu(yeni_c, b)
        eski, eski_c = None, ""
        for metin in metinler:
            for c_ in _cumleler(metin):
                y = _yer_turu(c_, b)
                if y:
                    eski, eski_c = y, c_
        k1, k2 = kisiler(eski_c), kisiler(yeni_c)
        if k1 and k2 and not (k1 & k2):
            continue        # aynı ad, başka kişinin eşyası (A'nın sopası ≠ B'nin sopası)
        if eski and eski != yeni:
            out.append(("mantik", f"Parça sınırı: '{b}' bu parçanın sonunda {'elde' if eski == 'el' else 'yerde'}, sonraki parçanın "
                        f"başında {'elde' if yeni == 'el' else 'yerde'}; arada kamera dışında değişmiş.",
                        f"Değişimi bir çekimde göster ya da sonraki parçanın durumunu bu parçanın bittiği hâle uydur.", 26))
    return out


@router.post("/api/film/kural-denetle")
def kural_denetle(govde: dict):
    return {"sorunlar": mantik_denetle(govde.get("plan") or {})}


def _konusma_satiri(plan, s, c):
    """Konuşan kime bakar: çekimde başka bir kişi adı geçiyorsa ona; tepki varsa dinleyene; yoksa (kuşlara / kendi
    kendine) bakış yönü yazılmaz."""
    r = c.get("replik") or {}
    kim = r.get("kim") or ""
    if not ekranda_mi(plan, c):     # yüzü kapalı / ekran dışı: "face clearly visible" YAZILMAZ; görünen yüz dinleyeninki
        dn = _dinleyen(plan, c, kim)
        bas = (f"{kim} speaks from behind the mask" if yuz_kapali(_konusan(plan, kim)) else f"{kim}'s voice is heard")
        return bas + (f"; {dn}'s face stays clearly visible as {dn} listens." if dn else ".")
    metin = " ".join([c.get("aksiyon") or "", c.get("tepki") or ""])
    diger = [_ad(o) for o in plan.get("oyuncular") or [] if _ad(o) and _ad(o) != kim and _gecer(_ad(o), metin)]
    if diger:
        return f"{kim} looks at {diger[0]} and says one short line, face clearly visible."
    if any(_ad(o) and _ad(o) != kim and _gecer(_ad(o), c.get("tepki") or "") for o in plan.get("oyuncular") or []):
        return f"{kim} looks at the listener and says one short line, face clearly visible."
    return f"{kim} says one short line, face clearly visible."


def magi_prompt(plan, s, onceki_son_kare=True, oran="9:16"):
    """MAGI-2 image-to-video istemi: ilk kare = önceki parçanın son karesi (ya da parçanın anahtar karesi);
    durum satırı + adlandırılmış kişiler + çekim başına tek eylem. Sesler sonra ElevenLabs + Kling ile eklenir."""
    mekan = next((m for m in plan.get("mekanlar") or [] if m.get("ad") == s.get("mekan")), None)
    try:
        g_, y_ = (float(x) for x in str(oran).split(":"))
    except ValueError:
        g_, y_ = 9, 16
    p = [f"Cinematic live-action film, {'vertical' if y_ > g_ else 'horizontal' if g_ > y_ else 'square'} {oran}."]
    p.append(("The first frame is the last frame of the previous shot: continue directly from it, same people, clothes, "
              "props and light." if onceki_son_kare else "Start exactly from the first frame.")
             + " Keep every face exactly as in the first frame.")
    if mekan:
        p.append("PLACE: " + _yer_satiri(mekan))
    if s.get("durum"):
        p.append("STATE AT THE FIRST FRAME (stays true until a shot changes it): " + s["durum"].rstrip(". ") + ".")
    # yalnız bu parçada geçen kişiler: geçmeyen birinin tarifi modeli onu sahneye koymaya iter.
    # "Masked man A, B and C" yazımı da B ve C'yi sayar (ön ek + tek harf/kelime).
    metin = " ".join([s.get("durum") or "", s.get("kare") or ""] + [(c.get("aksiyon") or "") + " " + ((c.get("replik") or {}).get("kim") or "")
                                                                    for c in s.get("cekimler") or []])
    gorunus = [f"{_ad(o)}: {o['gorunus']}" for o in plan.get("oyuncular") or []
               if o.get("gorunus") and _gecer(_ad(o), metin)]
    if gorunus:
        p.append("PEOPLE: " + "; ".join(gorunus) + ".")
    for c in s.get("cekimler") or []:
        satir = f"[{c['bas']:g}-{c['son']:g}s] " + (f"{str(c['kadraj']).capitalize()}: " if c.get("kadraj") else "") + _cumle(c.get("aksiyon"))
        if c.get("replik"):
            r = c["replik"]
            satir += " " + _konusma_satiri(plan, s, c)
        p.append(satir)
    ses = s.get("ses") or {}
    katman = "; ".join(v for v in (ses.get("yakin"), ses.get("orta"), ses.get("uzak")) if v)
    p.append("Audio: " + (katman + ". " if katman else "") + "Natural sound only. Spoken lines are very short.")
    p.append(MAGI_NEGATIF)
    return bicim(temizle("\n".join(p)))


# ---------------- arka plan işleri (takipçi donmasın) ----------------
_ARKA = {}
_AKILIT = threading.Lock()


def arka_planda(anahtar, fn):
    """İlk çağrıda fn'i iş parçacığında başlatır; bitene kadar None; bitince sonucu (ya da hatayı) döndürür."""
    with _AKILIT:
        d = _ARKA.get(anahtar)
        if d is None:
            _ARKA[anahtar] = d = {"bitti": False}

            def calis():
                try:
                    d["sonuc"] = fn()
                except Exception as e:   # noqa: BLE001
                    d["hata"] = str(e)[:500]
                d["bitti"] = True
            threading.Thread(target=calis, daemon=True).start()
            return None
        if not d["bitti"]:
            return None
        _ARKA.pop(anahtar)
    if d.get("hata"):
        raise RuntimeError(d["hata"])
    return d["sonuc"]


def _ffmpeg(*args):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg: " + r.stderr[-400:])


def _sure(yol):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(yol)],
                         capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def _ses_var(yol):
    return bool(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0",
                                str(yol)], capture_output=True, text=True).stdout.strip())


def _ilk(ciktilar_n, onek):
    return next((d for d in ciktilar_n if (d.get("tip") or "").startswith(onek) and d.get("yol")), None)


def _yerel(d):
    return S._yerel_yol(d["yol"])


def _kayit(yol, tip, **ek):
    return {"yol": f"/veri/ciktilar/{Path(yol).name}", "tip": tip, **ek}


# ---------------- paralel fal adımı (bağımsız parçalar aynı anda) ----------------
PARALEL = S.VERI / "onbellek" / "paralel"
PARALEL.mkdir(parents=True, exist_ok=True)


def paralel_fal(iid, adim, ciktilar):
    """adim["alt"]: fal alt adımları. Hepsi aynı anda gönderilir; hepsi bitince çıktılar alt sırasıyla döner (her alt
    adımın dosyalarına "alt": n eklenir). Durum dosyada: sunucu yeniden başlasa da çift gönderim olmaz."""
    dosya = PARALEL / f"{iid}_{len(ciktilar)}.json"
    d = json.loads(dosya.read_text()) if dosya.exists() else {"rid": [None] * len(adim["alt"]), "sonuc": [None] * len(adim["alt"])}
    for n, a in enumerate(adim["alt"]):
        if d["sonuc"][n] is not None:
            continue
        if not d["rid"][n]:
            girdi = S._yer_tutucu_coz(a["girdi"], ciktilar)
            girdi = {k: S.fal_url(v) if (isinstance(v, (str, list)) and S._medya_alani(k)) else v for k, v in girdi.items()}
            d["rid"][n] = fk.gonder(a["endpoint"], girdi)
            dosya.write_text(json.dumps(d))
            continue
        durum, _ = fk.durum(a["endpoint"], d["rid"][n])
        if durum != "bitti":
            continue
        try:
            ham = fk.sonuc(a["endpoint"], d["rid"][n])
            dosyalar = S._sonuc_dosyalari(iid, f"{len(ciktilar)}_{n}", ham)
            taslak = ham.get("draft_id") if isinstance(ham, dict) else None
            if fk.SAHTE and a["girdi"].get("draft"):
                taslak = "sahte-taslak-" + uuid.uuid4().hex[:6]
            for x in dosyalar:
                x["alt"] = n
                if taslak:
                    x["draft_id"] = taslak
            if not dosyalar:
                raise RuntimeError("Model sonuç döndürdü ama dosya yok.")
        except Exception as e:   # noqa: BLE001
            if not a.get("atlanabilir"):
                raise
            dosyalar = [{"atlandi": True, "alt": n, "hata": str(e)[:200]}]
        d["sonuc"][n] = dosyalar
        dosya.write_text(json.dumps(d))
    if any(x is None for x in d["sonuc"]):
        return None
    dosya.unlink(missing_ok=True)
    return [x for liste in d["sonuc"] for x in liste]


def alt_cikti(ciktilar_n, alt, onek):
    return next((d for d in ciktilar_n if d.get("alt") == alt and (d.get("tip") or "").startswith(onek) and d.get("yol")), None)


def kuyruk_kes(iid, adim, ciktilar):
    """Önceki parçaların son KUYRUK_SN saniyesi + son kare (devam referansı). adim["kaynak"]: [[adim_no, alt], ...]"""
    sonuc = []
    for n, (a, alt) in enumerate(adim["kaynak"]):
        v = alt_cikti(ciktilar[a], alt, "video")
        if not v:
            raise RuntimeError("Devam için önceki parçanın videosu yok.")
        yol = _yerel(v)
        sure = _sure(yol)
        hedef = S.CIKTI / f"{iid}_kuyruk_{len(ciktilar)}_{n}.mp4"
        bas = max(0.0, sure - KUYRUK_SN)
        if sure - bas < 1.9:   # Seedance video referansı en az 1.8 sn ister: kısa videoyu son kareyle uzat
            _ffmpeg("-i", yol, "-vf", f"tpad=stop_mode=clone:stop_duration={2.0 - (sure - bas):.2f},fps=24", "-an", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", hedef)
        else:
            _ffmpeg("-ss", f"{bas:.3f}", "-i", yol, "-vf", "fps=24", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", hedef)
        kare = alt_cikti(ciktilar[a], alt, "image")
        if not kare:
            k_yol = S.CIKTI / f"{iid}_sonkare_{len(ciktilar)}_{n}.png"
            _ffmpeg("-sseof", "-0.1", "-i", yol, "-frames:v", "1", k_yol)
            kare = _kayit(k_yol, "image/png")
        sonuc += [_kayit(hedef, "video/mp4", alt=n), {**kare, "alt": n}]
    return sonuc


S.YEREL_ISLEMLER["paralel_fal"] = paralel_fal
S.YEREL_ISLEMLER["kuyruk_kes"] = kuyruk_kes


# ---------------- Adım 6: sekans motoru ----------------
def _gruplar(sahneler):
    """Devam eden parçalar aynı grupta (sırayla üretilir); bağımsız gruplar paralel."""
    gruplar = []
    for k, s in enumerate(sahneler):
        if k and s.get("devam") and gruplar:
            gruplar[-1].append(k)
        else:
            gruplar.append([k])
    return gruplar


def _metin(s):
    return " ".join([s.get("ozet", ""), s.get("kare", ""), s.get("merak", "")] +
                    [c.get("aksiyon", "") for c in s.get("cekimler") or []]).lower()


def _kid_haritasi(karakterler):
    """@Etiket → kid (kayıtlı kişiler)."""
    harita = {}
    for kid in karakterler or []:
        try:
            k = S._karakter_oku(kid)
        except HTTPException:
            continue
        harita["@" + S.etiket_adi(k["ad"])] = kid
    return harita


def parca_referanslari(plan, s, karakterler):
    """Bu parça için (karakter kid'leri, eşya id'leri, mekân id'si, stil id'si, kostüm varyantları)."""
    var = plan.get("varliklar") or {}
    harita = _kid_haritasi(karakterler)
    kim = _kimler(plan, s)
    kidler = [harita[e] for e in kim if e in harita] or [k for e, k in harita.items() if e.lower() in _metin(s)]
    esyalar = [vid for ad, vid in (var.get("esyalar") or {}).items() if vid and ad.lower() in _metin(s)]
    mekan = (var.get("mekanlar") or {}).get(s.get("mekan"))
    varyant = {harita[e]: v for e, v in (s.get("kostum") or {}).items() if e in harita}
    return kidler, esyalar, mekan, var.get("stil"), varyant


def _ses_ornekleri(kidler):
    """Konuşan kayıtlı kişilerin ses örnekleri (Seedance @Audio: yalnız tını). En çok 4 × ~6 sn (toplam ≤ 30 sn)."""
    sonuc = []
    for kid in kidler[:4]:
        try:
            k = S._karakter_oku(kid)
        except HTTPException:
            continue
        x = k.get("kit") or {}
        if x.get("ses_ornegi") and x.get("ses_ornegi_ses") == x.get("ses_id"):
            sonuc.append((x["ses_ornegi"], "@" + S.etiket_adi(k["ad"])))
    return sonuc


def seedance_girdisi(plan, s, kare, karakterler, ayar, devam_ref=None):
    """Tek parça için Seedance 2.5 girdisi. devam_ref: (video yer tutucusu, son kare yer tutucusu)."""
    import varlik as V
    kidler, esyalar, mekan, stil, varyant = parca_referanslari(plan, s, karakterler)
    ilk = devam_ref[1] if devam_ref else kare
    urller, satirlar = V.film_referanslari(kidler, esyalar, mekan, stil, varyant, en_fazla=8)
    gorseller = ([ilk] if ilk else []) + urller
    satirlar = [re.sub(r"^@Image(\d+)", lambda m: f"@Image{int(m.group(1)) + (1 if ilk else 0)}", x) for x in satirlar]
    if ilk:
        satirlar.insert(0, "@Image1: " + ("the LAST FRAME of the previous part (this part starts from it)." if devam_ref
                                          else "the drawn first frame of this sequence."))
    ses_satir, sesler = [], []
    if ayar["ses_yolu"] == "a":
        for n, (yol, et) in enumerate(_ses_ornekleri(kidler), 1):
            sesler.append(yol)
            ses_satir.append(f"@Audio{n}: voice timbre reference for {et} only (a sample; the film has its own new lines); "
                             f"{et}'s voice in the film sounds like this person speaking Turkish.")
    q = SEEDANCE[ayar["kalite"]]
    g = {"prompt": seedance_prompt(plan, s, satirlar, 1 if ilk else None, bool(devam_ref), ses_satir, ayar["ses_yolu"]),
         "image_urls": gorseller, "duration": str(int(s.get("sure", 12))), "resolution": q["resolution"],
         "aspect_ratio": ayar["oran"] if ayar["oran"] in ("16:9", "9:16", "1:1", "4:3", "3:4", "21:9") else "auto",
         "generate_audio": ayar["ses_yolu"] == "a", "return_last_frame": True, "task": "reference"}
    if q.get("draft"):
        g["draft"] = True
    if devam_ref:
        g["video_urls"] = [devam_ref[0]]
    if sesler:
        g["audio_urls"] = sesler
    giris_sn = KUYRUK_SN if devam_ref else 0
    return {"tur": "fal", "endpoint": q["endpoint"], "girdi": g, "sahne": plan["sahneler"].index(s),
            "fiyat_girdi": {"duration": int(s.get("sure", 12)) + giris_sn, "resolution": q["resolution"]},
            "ad_ek": f"Parça {plan['sahneler'].index(s) + 1}"}


def _istem_sorunlari(plan, k, a):
    import kapi
    g = a["girdi"]
    return kapi.istem_denetle(g["prompt"], {"Image": len(g.get("image_urls") or []), "Video": len(g.get("video_urls") or []),
                                            "Audio": len(g.get("audio_urls") or [])}, plan, k)


def istem_kapisi(plan, k, a):
    """İstem kapısı: modele gidecek son metin temiz değilse ücretli adım kurulmaz (409)."""
    sorun = _istem_sorunlari(plan, k, a)
    if sorun:
        raise HTTPException(409, f"Parça {k + 1} için yapay zekâya gidecek tarifte sorun var: "
                            + " ".join(x["sorun"] for x in sorun[:3]) + " Planı Kontrol adımından yeniden geçir.")
    return a


def sekans_adimlari(plan, kareler, karakterler, ayar, taslaklar=None):
    """ayar: {kalite, oran, ses_yolu: a|b, altyazi, rotus, muzik, ek_kareler}. taslaklar: {k: draft_id} → yükseltme."""
    sahneler = plan["sahneler"]
    if len(kareler) != len(sahneler):
        raise HTTPException(400, "Her parçanın bir ilk karesi olmalı.")
    adimlar, parca = [], {}     # parca[k] = (adım no, alt no)
    if taslaklar:   # yükselt: taslaklar 1080p'ye tamamlanır (paralel, tek tur)
        alt = [{"tur": "fal", "endpoint": TASLAK_TAMAMLA, "girdi": {"draft_id": taslaklar[k], "resolution": "1080p"},
                "fiyat_girdi": {"duration": int(sahneler[k].get("sure", 12)), "resolution": "1080p"}, "ad_ek": f"Parça {k + 1} → 1080p"}
               for k in range(len(sahneler))]
        adimlar.append({"tur": "yerel", "islem": "paralel_fal", "alt": alt, "ad": f"{len(alt)} parça 1080p'ye yükseltiliyor (aynı anda)"})
        parca = {k: (0, k) for k in range(len(sahneler))}
    else:
        gruplar = _gruplar(sahneler)
        tur = 0
        devam_ref = {}
        while True:
            bu = [(g, g[tur]) for g in gruplar if len(g) > tur]
            if not bu:
                break
            alt = []
            for g, k in bu:
                alt.append(istem_kapisi(plan, k, seedance_girdisi(plan, sahneler[k], kareler[k], karakterler, ayar, devam_ref.get(k))))
                parca[k] = (len(adimlar), len(alt) - 1)
            adimlar.append({"tur": "yerel", "islem": "paralel_fal", "alt": alt,
                            "ad": (f"{len(alt)} parça aynı anda" if len(alt) > 1 else f"Parça {bu[0][1] + 1}") + " · Seedance 2.5"})
            devam_eden = [(g, k) for g, k in bu if len(g) > tur + 1]
            if devam_eden:
                adimlar.append({"tur": "yerel", "islem": "kuyruk_kes", "ad": "Devam için önceki parçanın sonu (ücretsiz)",
                                "kaynak": [list(parca[k]) for _, k in devam_eden]})
                ka = len(adimlar) - 1
                for n, (g, k) in enumerate(devam_eden):
                    devam_ref[g[tur + 1]] = (f"@{ka}.video.{n}", f"@{ka}.gorsel.{n}")
            tur += 1
    # (b) yolu: replikler ElevenLabs, konuşma çekimleri Kling LipSync
    dudak = []   # [{k, bas, son, adim}]
    tts = {}
    if ayar["ses_yolu"] == "b":
        import hikaye as H
        sesler = H._ses_ata(_kit_sesleri(plan, karakterler))
        for k, s in enumerate(sahneler):
            for ci, c in enumerate(s.get("cekimler") or []):
                r = c.get("replik")
                if r and r.get("metin"):
                    metin = (f"[{r['ton']}] " if r.get("ton") else "") + r["metin"]
                    adimlar.append({"tur": "elevenlabs", "metin": metin, "ses_id": H._konusan_ses(sesler, r.get("kim")), "model": TTS_MODEL})
                    tts[(k, ci)] = len(adimlar) - 1
        for (k, ci), ta in tts.items():
            c = sahneler[k]["cekimler"][ci]
            if not ekranda_mi(plan, c):
                continue        # maske arkası / ekran dışı ses: ElevenLabs sesi karışıma girer, dudak eşlemeye GİTMEZ
            adimlar.append({"tur": "yerel", "islem": "konusma_parcasi", "ad": f"Parça {k + 1} çekim {ci + 1}: konuşmayı ayır (ücretsiz)",
                            "video": list(parca[k]), "ses_adim": ta, "bas": c["bas"], "son": c["son"]})
            pa = len(adimlar) - 1
            adimlar.append({"tur": "fal", "endpoint": DUDAK_EP, "atlanabilir": True, "ad_ek": f"Parça {k + 1} çekim {ci + 1} dudak senkronu",
                            "girdi": {"video_url": f"@{pa}.video", "audio_url": f"@{pa}.ses"},
                            "fiyat_girdi": {"duration": max(2, min(10, c["son"] - c["bas"]))}})
            dudak.append({"k": k, "parca_adim": pa, "adim": len(adimlar) - 1})
        efektler = [[k, "; ".join(v for v in (s.get("ses") or {}).values() if v), s.get("sure", 12)]
                    for k, s in enumerate(sahneler) if any((s.get("ses") or {}).values())]
    else:
        efektler = []
    sesler_adim = None
    if efektler or (ayar.get("muzik") and plan.get("muzik")):
        adimlar.append({"tur": "yerel", "islem": "hikaye_sesler", "ad": "Ortam sesleri ve fon müziği · ElevenLabs (kredi)",
                        "efektler": efektler, "muzik": plan.get("muzik") if ayar.get("muzik") else "",
                        "toplam": sum(s.get("sure", 12) for s in sahneler) + sum((s.get("flashback") or {}).get("sure", 0) for s in sahneler),
                        "detay": "ElevenLabs kredisi — dolar harcamaz"})
        sesler_adim = len(adimlar) - 1
    adimlar.append({"tur": "yerel", "islem": "sekans_birlestir", "ad": "Parçaları birleştir, rötuş, flashback, ses karışımı (ücretsiz)",
                    "parcalar": [list(parca[k]) for k in range(len(sahneler))], "oran": ayar["oran"], "ses_yolu": ayar["ses_yolu"],
                    "dudak": dudak, "tts": [[k, ci, a] for (k, ci), a in tts.items()], "sesler_adim": sesler_adim,
                    "rotus": ayar.get("rotus", True), "plan": _plan_ozeti(plan), "ek_kareler": ayar.get("ek_kareler") or {}})
    adimlar.append({"tur": "yerel", "islem": "kalite_kontrol", "ad": "Kalite kontrol: kareler + Türkçe transkript (abonelik, ücretsiz)",
                    "birlestir": len(adimlar) - 1, "plan": _plan_ozeti(plan), "karakterler": list(karakterler or [])})
    if ayar.get("altyazi", True):
        adimlar.append({"tur": "yerel", "islem": "kelime_altyazi", "ad": "Kelime kelime renkli altyazı (ücretsiz)",
                        "birlestir": len(adimlar) - 2, "kalite": len(adimlar) - 1, "oran": ayar["oran"], "plan": _plan_ozeti(plan)})
    adimlar.append({"tur": "yerel", "islem": "film_topla", "ad": "Filmi teslim et (ücretsiz)", "birlestir": len(adimlar) - (3 if ayar.get("altyazi", True) else 2),
                    "kalite": len(adimlar) - (2 if ayar.get("altyazi", True) else 1),
                    "altyazi": len(adimlar) - 1 if ayar.get("altyazi", True) else None, "parcalar": [list(parca[k]) for k in range(len(sahneler))]})
    return adimlar


def _kit_sesleri(plan, karakterler):
    """Kayıtlı kişinin kimlik kartındaki sabit ses → plan oyuncusuna ses_id (hikaye._ses_ata okur)."""
    harita = _kid_haritasi(karakterler)
    p = json.loads(json.dumps(plan))
    for o in p.get("oyuncular") or []:
        kid = harita.get(o.get("etiket") or "")
        if kid and not o.get("ses_id"):
            sid = (S._karakter_oku(kid).get("kit") or {}).get("ses_id")
            if sid:
                o["ses_id"] = sid
        if kid and not o.get("cinsiyet"):
            o["cinsiyet"] = (S._karakter_oku(kid).get("kit") or {}).get("cinsiyet", "")
    return p


def _plan_ozeti(plan):
    """Yerel adımların ihtiyaç duyduğu kadarı (zincirde saklanır)."""
    return {"baslik": plan.get("baslik"), "sahneler": [{"id": s.get("id"), "sure": s.get("sure", 12), "ozet": s.get("ozet", ""),
                                                        "cekimler": s.get("cekimler") or [], "flashback": s.get("flashback"),
                                                        "kare": (s.get("kare") or "")[:400]} for s in plan["sahneler"]],
            "oyuncular": [{"ad": o.get("ad"), "etiket": o.get("etiket")} for o in plan.get("oyuncular") or []]}


# ---------------- (b) konuşma parçası: çekimi ayır, repliği hazırla ----------------
def konusma_parcasi(iid, adim, ciktilar):
    a, alt = adim["video"]
    v = alt_cikti(ciktilar[a], alt, "video")
    ses = _ilk(ciktilar[adim["ses_adim"]], "audio")
    if not v or not ses:
        raise RuntimeError("Konuşma parçası için video/ses yok.")
    yol = _yerel(v)
    toplam = _sure(yol) or 2.0
    bas = min(float(adim["bas"]), max(0.0, toplam - 2.0))
    son = min(max(float(adim["son"]), bas + 2.0), bas + 10.0, max(toplam, bas + 2.0))
    hedef = S.CIKTI / f"{iid}_konus_{len(ciktilar)}.mp4"
    # Kling LipSync: 720–1920 px, 2–10 sn. Kısa kenar 720'ye büyütülür; birleştirirken yine hedef boyuta iner.
    _ffmpeg("-ss", f"{bas:.3f}", "-i", yol, "-t", f"{son - bas:.3f}", "-vf",
            "scale='if(gt(iw,ih),-2,720)':'if(gt(iw,ih),720,-2)',tpad=stop_mode=clone:stop_duration=2,fps=24",
            "-t", f"{son - bas:.3f}", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", hedef)
    s_hedef = S.CIKTI / f"{iid}_konus_{len(ciktilar)}.mp3"
    _ffmpeg("-i", _yerel(ses), "-af", f"adelay=300|300,apad,atrim=0:{son - bas:.3f}", "-ar", "44100", "-ac", "2", s_hedef)
    return [_kayit(hedef, "video/mp4", bas=bas, son=son), _kayit(s_hedef, "audio/mpeg", bas=bas)]


S.YEREL_ISLEMLER["konusma_parcasi"] = konusma_parcasi


# ---------------- birleştirme (rötuş, flashback, ses) ----------------
BOYUT = {"9:16": (720, 1280), "16:9": (1280, 720), "1:1": (960, 960), "4:5": (864, 1080), "3:4": (810, 1080), "4:3": (1080, 810)}


def _normalize(giris, hedef, g, y, rotus, ses_tut, bas=None, sure=None):
    vf = f"scale={g}:{y}:force_original_aspect_ratio=increase,crop={g}:{y},fps=24,setsar=1" + ("," + RENK_ROTUS if rotus else "") + ",format=yuv420p"
    kes = (["-ss", f"{bas:.3f}"] if bas else []) + (["-t", f"{sure:.3f}"] if sure else [])
    if ses_tut and _ses_var(giris):
        _ffmpeg(*kes, "-i", giris, "-vf", vf, "-af", "aresample=44100,aformat=channel_layouts=stereo", "-c:v", "libx264", "-crf", "18",
                "-c:a", "aac", "-b:a", "192k", hedef)
    else:
        uz = sure or _sure(giris)
        _ffmpeg(*kes, "-i", giris, "-f", "lavfi", "-t", f"{uz:.3f}", "-i", "anullsrc=r=44100:cl=stereo", "-vf", vf, "-map", "0:v",
                "-map", "1:a", "-shortest", "-c:v", "libx264", "-crf", "18", "-c:a", "aac", hedef)


def _flashback_klibi(iid, gorsel, onceki_kare, g, y, sure, n):
    """Donuk kare (0.3 sn, hafif yaklaşma) → beyaz parlama → solgun, vinyetli hatıra görseli (yavaş yaklaşma) + vınlama."""
    hedef = S.CIKTI / f"{iid}_fb_{n}.mp4"
    kare_sn = int(sure * 24)
    _ffmpeg("-i", onceki_kare, "-i", gorsel,   # tek kare girişler: zoompan her giriş karesinden d kare üretir
            "-f", "lavfi", "-t", f"{sure + 0.3:.2f}", "-i", "anoisesrc=c=pink:a=0.25",
            "-filter_complex",
            f"[0:v]scale={g}:{y}:force_original_aspect_ratio=increase,crop={g}:{y},zoompan=z='1+0.004*on':d=8:s={g}x{y}:fps=24,"
            f"fade=t=out:st=0.2:d=0.1:color=white,setsar=1,format=yuv420p[a];"
            f"[1:v]scale={g * 2}:{y * 2}:force_original_aspect_ratio=increase,crop={g * 2}:{y * 2},"
            f"zoompan=z='1+0.0015*on':d={kare_sn}:s={g}x{y}:fps=24,hue=s=0.35,colorbalance=rs=0.06:bs=-0.05,vignette,"
            f"fade=t=in:st=0:d=0.25:color=white,fade=t=out:st={sure - 0.25:.2f}:d=0.25:color=white,setsar=1,format=yuv420p[b];"
            f"[a][b]concat=n=2:v=1:a=0[v];"
            f"[2:a]highpass=f=300,lowpass=f=3000,afade=t=in:d=0.15,afade=t=out:st={sure - 0.2:.2f}:d=0.4,volume=0.6,"
            f"aresample=44100,aformat=channel_layouts=stereo[s]",
            "-map", "[v]", "-map", "[s]", "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-shortest", hedef)
    return hedef


def sekans_birlestir(iid, adim, ciktilar):
    oran = adim.get("oran") or "9:16"
    g, y = BOYUT.get(oran, (720, 1280))
    plan = adim["plan"]
    gecici = S.CIKTI / f"{iid}_birlestir"
    gecici.mkdir(exist_ok=True)
    dudak = {}
    for d in adim.get("dudak") or []:
        v = _ilk(ciktilar[d["adim"]], "video")
        p = _ilk(ciktilar[d["parca_adim"]], "video")
        if v and p:
            dudak.setdefault(d["k"], []).append((p.get("bas", 0), p.get("son", 0), _yerel(v)))
    parcalar, cizelge, zaman = [], [], 0.0
    for k, (a, alt) in enumerate(adim["parcalar"]):
        v = alt_cikti(ciktilar[a], alt, "video")
        if not v:
            raise RuntimeError(f"Parça {k + 1} videosu yok.")
        kaynak = _yerel(v)
        ses_tut = adim.get("ses_yolu") == "a"
        # (b): dudak senkronlu çekimler parçanın içine yerleştirilir
        bolumler, imlec = [], 0.0
        toplam = _sure(kaynak)
        for bas, son, dyol in sorted(dudak.get(k, [])):
            if bas < imlec - 0.05 or son > toplam + 0.05:   # çakışan / taşan konuşma parçası: atla
                continue
            if bas > imlec + 0.05:
                bolumler.append((kaynak, imlec, bas - imlec))
            bolumler.append((dyol, 0.0, son - bas))
            imlec = son
        if bolumler and imlec < toplam - 0.05:
            bolumler.append((kaynak, imlec, toplam - imlec))
        s = plan["sahneler"][k]
        fb = s.get("flashback") or {}
        fb_gorsel = (adim.get("ek_kareler") or {}).get(f"{s.get('id')}_fb") or fb.get("gorsel")
        hedefler = []
        if not bolumler:
            bolumler = [(kaynak, 0.0, None)]
        for n, (yol, bas, sure) in enumerate(bolumler):
            h = gecici / f"p{k}_{n}.mp4"
            _normalize(yol, h, g, y, adim.get("rotus", True), ses_tut, bas, sure)
            hedefler.append(h)
        if len(hedefler) > 1:
            birlesik = gecici / f"p{k}.mp4"
            _birlestir_dosyalar(hedefler, birlesik)
        else:
            birlesik = hedefler[0]
        parca_bas = zaman
        if fb and fb_gorsel:   # flashback: parçayı t'de böl, araya hatıra klibi
            t = min(float(fb.get("zaman", 1)), _sure(birlesik) - 0.3)
            on, arka = gecici / f"p{k}_on.mp4", gecici / f"p{k}_arka.mp4"
            _ffmpeg("-i", birlesik, "-t", f"{t:.3f}", "-c:v", "libx264", "-crf", "18", "-c:a", "aac", on)
            _ffmpeg("-ss", f"{t:.3f}", "-i", birlesik, "-c:v", "libx264", "-crf", "18", "-c:a", "aac", arka)
            son_kare = gecici / f"p{k}_son.png"
            _ffmpeg("-sseof", "-0.05", "-i", on, "-frames:v", "1", son_kare)
            klip = _flashback_klibi(iid, S._yerel_yol(fb_gorsel), son_kare, g, y, float(fb.get("sure", 1.5)), k)
            parcalar += [on, klip, arka]
            cizelge.append({"k": k, "bas": parca_bas, "fb": {"bas": parca_bas + t, "sure": _sure(klip)}})
            zaman += _sure(on) + _sure(klip) + _sure(arka)
        else:
            parcalar.append(birlesik)
            cizelge.append({"k": k, "bas": parca_bas, "fb": None})
            zaman += _sure(birlesik)
    ham = gecici / "ham.mp4"
    _birlestir_dosyalar(parcalar, ham)
    # ses: (a) modelin sesi (konuşma+ortam) zaten içinde; (b) replik + efekt eklenir; ikisinde de müzik kısılarak
    hedef = S.CIKTI / f"{iid}_film_temiz.mp4"
    _ses_karistir(ham, hedef, adim, ciktilar, cizelge, plan, zaman)
    (S.CIKTI / f"{iid}_cizelge.json").write_text(json.dumps(cizelge))
    shutil.rmtree(gecici, ignore_errors=True)
    return [_kayit(hedef, "video/mp4", film_temiz=True),
            {"yol": f"/veri/ciktilar/{iid}_cizelge.json", "tip": "application/json", "cizelge": cizelge}]


def _birlestir_dosyalar(dosyalar, hedef):
    girisler, f = [], []
    for n, d in enumerate(dosyalar):
        girisler += ["-i", str(d)]
        f.append(f"[{n}:v][{n}:a]")
    _ffmpeg(*girisler, "-filter_complex", "".join(f) + f"concat=n={len(dosyalar)}:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "192k", hedef)


def _cizelgede(cizelge, k, t):
    """Parça k'nin içindeki t anı → filmdeki an (flashback araya girdiyse kayar)."""
    c = cizelge[k]
    ek = c["fb"]["sure"] if c.get("fb") and c["bas"] + t >= c["fb"]["bas"] else 0
    return c["bas"] + t + ek


def _ses_karistir(ham, hedef, adim, ciktilar, cizelge, plan, toplam):
    girisler, filtre, katman = ["-i", str(ham)], [], []
    gi = 1

    def ekle(yol):
        nonlocal gi
        girisler.extend(["-i", str(yol)])
        gi += 1
        return gi - 1
    filtre.append("[0:a]aresample=44100,aformat=channel_layouts=stereo[model]")
    katman.append("[model]")
    konusma = []
    if adim.get("ses_yolu") == "b":
        for k, ci, a in adim.get("tts") or []:
            d = _ilk(ciktilar[a], "audio")
            if not d:
                continue
            c = plan["sahneler"][k]["cekimler"][ci]
            ms = int(_cizelgede(cizelge, k, float(c["bas"]) + 0.3) * 1000)
            n = ekle(_yerel(d))
            filtre.append(f"[{n}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms},volume=1.5[k{len(konusma)}]")
            konusma.append(f"[k{len(konusma)}]")
    muzik = None
    if adim.get("sesler_adim") is not None:
        efekt = []
        for d in ciktilar[adim["sesler_adim"]]:
            if d.get("efekt") and d.get("sahne", 99) < len(cizelge):
                k = d["sahne"]
                n = ekle(_yerel(d))
                ms = int(cizelge[k]["bas"] * 1000)
                filtre.append(f"[{n}:a]aresample=44100,aformat=channel_layouts=stereo,afade=t=in:d=0.3,volume=0.5,adelay={ms}|{ms}[e{len(efekt)}]")
                efekt.append(f"[e{len(efekt)}]")
            elif d.get("muzik"):
                n = ekle(_yerel(d))
                filtre.append(f"[{n}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{toplam:.3f},"
                              f"afade=t=out:st={max(0, toplam - 2):.3f}:d=2,volume=0.3[muz]")
                muzik = "[muz]"
        if efekt:
            filtre.append("".join(efekt) + f"amix=inputs={len(efekt)}:normalize=0:duration=longest[ef]")
            katman.append("[ef]")
    if konusma:
        filtre.append("".join(konusma) + f"amix=inputs={len(konusma)}:normalize=0:duration=longest[kon]")
        katman.append("[kon]")
    if muzik:   # konuşma varken müzik kısılır (anahtar: konuşma ya da modelin sesi)
        anahtar = "[kon]" if konusma else "[model]"
        katman.remove(anahtar)
        filtre.append(f"{anahtar}asplit=2[an1][an2]")
        katman.append("[an1]")
        filtre.append("[muz][an2]sidechaincompress=threshold=0.03:ratio=8:attack=15:release=450[muzk]")
        katman.append("[muzk]")
    filtre.append("".join(katman) + f"amix=inputs={len(katman)}:normalize=0:duration=first,atrim=0:{toplam:.3f},"
                  "loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    _ffmpeg(*girisler, "-filter_complex", ";".join(filtre), "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
            "-b:a", "192k", "-movflags", "+faststart", hedef)


S.YEREL_ISLEMLER["sekans_birlestir"] = sekans_birlestir


# ---------------- Adım 7: kalite kontrol ----------------
WHISPER_MODEL = Path.home() / ".cache/whisper-models/ggml-small.bin"
KK_TALIMATI = """You are the quality-control editor of a short AI-generated film. You get frames from the finished film (one
per shot, in order, labelled with part and shot), the script of each shot, and the Turkish transcript that speech
recognition heard. Find REAL, visible or audible defects only:
- iki_agiz: two people's mouths moving at the same time / the wrong person speaking;
- basliksiz: a headless or faceless body (character-sheet panels leaking into the film);
- fazla_kisi: extra people who are not in the script, or a duplicated character;
- kimlik: a saved character (@Name) who does not look like their identity photos (attached after the frames);
- replik: a spoken line missing, cut off, garbled or not Turkish (compare script vs transcript);
- diger: broken hands, text on screen, sudden jump in clothes/light/place.
Return ONLY JSON: {"sorunlar": [{"parca": <part number from 1>, "cekim": <shot number from 1>, "tur": "...",
"aciklama": "simple Turkish: what is wrong and what to redo"}], "genel": "one short Turkish sentence verdict"}"""


def transkript(video, hedef_json):
    """whisper-cli (yerel, ücretsiz): kelime kelime Türkçe metin + zaman. [{"t0", "t1", "metin"}]"""
    if fk.SAHTE or not WHISPER_MODEL.exists() or not shutil.which("whisper-cli"):
        return []
    wav = Path(str(hedef_json) + ".wav")
    _ffmpeg("-i", video, "-vn", "-ar", "16000", "-ac", "1", wav)
    r = subprocess.run(["whisper-cli", "-m", str(WHISPER_MODEL), "-l", "tr", "-f", str(wav), "-ml", "1", "-sow", "-oj", "-np",
                        "-of", str(hedef_json)[:-5] if str(hedef_json).endswith(".json") else str(hedef_json)],
                       capture_output=True, text=True, timeout=600)
    wav.unlink(missing_ok=True)
    try:
        d = json.loads(Path(hedef_json).read_text())
    except Exception:
        raise RuntimeError("Transkript okunamadı: " + r.stderr[-200:])
    return [{"t0": x["offsets"]["from"] / 1000, "t1": x["offsets"]["to"] / 1000, "metin": x["text"].strip()}
            for x in d.get("transcription", []) if x.get("text", "").strip()]


def _benzerlik(a, b):
    import difflib
    def norm(x):
        return re.sub(r"[^\wçğıöşü ]+", "", (x or "").lower().replace("i̇", "i")).split()
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def replik_denetimi(plan, cizelge, kelimeler):
    """Senaryodaki her repliği transkriptte o çekimin zamanında arar (deterministik, ücretsiz)."""
    sonuc = []
    for k, s in enumerate(plan["sahneler"]):
        for ci, c in enumerate(s.get("cekimler") or []):
            r = c.get("replik")
            if not r or k >= len(cizelge):
                continue
            t0, t1 = _cizelgede(cizelge, k, float(c["bas"])) - 0.5, _cizelgede(cizelge, k, float(c["son"])) + 1.5
            duyulan = " ".join(w["metin"] for w in kelimeler if t0 <= w["t0"] <= t1)
            oran = _benzerlik(r["metin"], duyulan)
            sonuc.append({"parca": k + 1, "cekim": ci + 1, "beklenen": r["metin"], "duyulan": duyulan, "benzerlik": round(oran, 2),
                          "tamam": oran >= 0.6})
    return sonuc


def kalite_kontrol(iid, adim, ciktilar):
    """Çıktı: rapor JSON'u (sorunlar + replik eşleşmesi + transkript). Hata olursa film yine teslim edilir."""
    def is_():
        import abonelik
        film = _ilk(ciktilar[adim["birlestir"]], "video")
        ciz = next((d.get("cizelge") for d in ciktilar[adim["birlestir"]] if d.get("cizelge") is not None), [])
        yol = _yerel(film)
        plan = adim["plan"]
        tj = S.CIKTI / f"{iid}_transkript.json"
        try:
            kelimeler = transkript(yol, tj)
        except Exception as e:   # noqa: BLE001
            kelimeler, hata = [], str(e)
        else:
            hata = None
        repl = replik_denetimi(plan, ciz, kelimeler) if kelimeler else []
        kareler, metin = [], []
        for k, s in enumerate(plan["sahneler"]):
            for ci, c in enumerate(s.get("cekimler") or []):
                if len(kareler) >= 12 or k >= len(ciz):
                    break
                t = _cizelgede(ciz, k, (float(c["bas"]) + float(c["son"])) / 2)
                f = S.CIKTI / f"{iid}_kk_{k}_{ci}.jpg"
                try:
                    _ffmpeg("-ss", f"{t:.2f}", "-i", yol, "-frames:v", "1", "-q:v", "4", f)
                except RuntimeError:
                    continue
                kareler.append(f"/veri/ciktilar/{f.name}")
                metin.append(f"Image {len(kareler)} = part {k + 1} shot {ci + 1}: {c.get('aksiyon', '')}"
                             + (f" | line by {c['replik']['kim']}: \"{c['replik']['metin']}\"" if c.get("replik") else ""))
        gorseller = list(kareler)
        for kid in (adim.get("karakterler") or [])[:3]:
            try:
                k_ = S._karakter_oku(kid)
            except HTTPException:
                continue
            if k_["gorseller"]:
                gorseller.append(k_["gorseller"][0])
                metin.append(f"Image {len(gorseller)}: identity photo of @{S.etiket_adi(k_['ad'])} (not a film frame).")
        metin.append("TRANSCRIPT (Turkish speech recognition): " + (" ".join(w["metin"] for w in kelimeler) or "(none)"))
        sahte = json.dumps({"sorunlar": [{"parca": 1, "cekim": 1, "tur": "iki_agiz", "aciklama": "Sahte denetim: iki kişi aynı anda konuşuyor gibi."}],
                            "genel": "Sahte kalite kontrol."}, ensure_ascii=False)
        try:
            if abonelik.kaynak() != "abonelik":
                raise RuntimeError("Kalite kontrol için Ayarlar'da 'Aboneliğimden' seçili olmalı.")
            sec = abonelik.secim()
            r = abonelik.sor(KK_TALIMATI, [{"rol": "user", "metin": "\n".join(metin), "gorseller": gorseller}], sec["saglayici"],
                             "sonnet" if sec["saglayici"] == "claude" else sec["model"], sahte=lambda: sahte, zaman=300)
            m = re.search(r"\{.*\}", r["metin"] or "", re.S)
            j = json.loads(m.group(0)) if m else {}
        except Exception as e:   # noqa: BLE001
            j = {"sorunlar": [], "genel": f"Görsel denetim yapılamadı: {str(e)[:120]}"}
        sorunlar = [x for x in j.get("sorunlar") or [] if isinstance(x, dict)]
        for x in repl:
            if not x["tamam"]:
                sorunlar.append({"parca": x["parca"], "cekim": x["cekim"], "tur": "replik",
                                 "aciklama": f"Replik duyulmadı ya da bozuk: beklenen “{x['beklenen']}”, duyulan “{x['duyulan'] or '—'}”."})
        rapor = {"sorunlar": sorunlar, "genel": j.get("genel") or "", "replikler": repl, "kelimeler": kelimeler,
                 "kareler": kareler, "transkript_hata": hata}
        y = S.CIKTI / f"{iid}_kalite.json"
        y.write_text(json.dumps(rapor, ensure_ascii=False))
        return [{"yol": f"/veri/ciktilar/{y.name}", "tip": "application/json", "kalite": True},
                {"tip": "text/plain", "metin": rapor["genel"]}]
    try:
        return arka_planda(f"kk:{iid}:{len(ciktilar)}", is_)
    except Exception as e:   # noqa: BLE001
        return [{"atlandi": True, "hata": str(e)[:200]}]


S.YEREL_ISLEMLER["kalite_kontrol"] = kalite_kontrol


# ---------------- Adım 8: kelime kelime renkli altyazı ----------------
RENKLER = [(255, 214, 10), (90, 200, 250), (255, 105, 180), (120, 230, 120)]   # konuşmacı başına vurgu rengi
FONT = next((f for f in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Black.ttf",
                         "/Library/Fonts/Arial Bold.ttf") if Path(f).exists()), None)


def _konusmaci(plan, cizelge, t):
    kisiler = []
    for o in plan.get("oyuncular") or []:
        kisiler.append((o.get("etiket") or o.get("ad") or "").lstrip("@").lower())
    for k, s in enumerate(plan["sahneler"]):
        if k >= len(cizelge):
            break
        for c in s.get("cekimler") or []:
            if c.get("replik") and _cizelgede(cizelge, k, float(c["bas"])) - 0.3 <= t <= _cizelgede(cizelge, k, float(c["son"])) + 1.0:
                kim = c["replik"]["kim"].lstrip("@").lower()
                n = next((i for i, x in enumerate(kisiler) if x and (x in kim or kim in x)), len(kisiler))
                return n % len(RENKLER)
    return 0


def obekler(kelimeler, en_cok=4, bosluk=0.7):
    """Kelimeleri ekranda birlikte duracak kısa öbeklere ayırır."""
    gruplar, simdiki = [], []
    for w in kelimeler:
        if simdiki and (len(simdiki) >= en_cok or w["t0"] - simdiki[-1]["t1"] > bosluk or simdiki[-1]["metin"][-1:] in ".?!"):
            gruplar.append(simdiki)
            simdiki = []
        simdiki.append(w)
    if simdiki:
        gruplar.append(simdiki)
    return gruplar


def _altyazi_resmi(oge, vurgu, renk, g, y, hedef):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGBA", (g, y), (0, 0, 0, 0))
    if oge:
        d = ImageDraw.Draw(im)
        boy = int(g * 0.072)
        font = ImageFont.truetype(FONT, boy) if FONT else ImageFont.load_default()
        kelimeler = [w["metin"].replace("i", "İ").replace("ı", "I").upper() for w in oge]   # Türkçe büyük harf
        bosluk = d.textlength(" ", font=font)
        genislik = [d.textlength(k, font=font) for k in kelimeler]
        # güvenli alan: kenarlardan %10, satır uzunsa iki satır
        satirlar, satir, en = [], [], g * 0.8
        for n, w_ in enumerate(genislik):
            if satir and sum(genislik[i] for i in satir) + bosluk * len(satir) + w_ > en:
                satirlar.append(satir)
                satir = []
            satir.append(n)
        satirlar.append(satir)
        y0 = int(y * 0.68) - len(satirlar) * boy // 2
        for si, satir in enumerate(satirlar):
            toplam = sum(genislik[i] for i in satir) + bosluk * (len(satir) - 1)
            x = (g - toplam) / 2
            for i in satir:
                d.text((x, y0 + si * int(boy * 1.2)), kelimeler[i], font=font, fill=(renk if i == vurgu else (255, 255, 255)) + (255,),
                       stroke_width=max(3, boy // 12), stroke_fill=(0, 0, 0, 255))
                x += genislik[i] + bosluk
    im.save(hedef)


def kelime_altyazi(iid, adim, ciktilar):
    def is_():
        film = _ilk(ciktilar[adim["birlestir"]], "video")
        ciz = next((d.get("cizelge") for d in ciktilar[adim["birlestir"]] if d.get("cizelge") is not None), [])
        rapor = _ilk(ciktilar[adim["kalite"]], "application/json") if adim.get("kalite") is not None else None
        kelimeler = []
        if rapor:
            try:
                kelimeler = json.loads(_yerel(rapor).read_text()).get("kelimeler") or []
            except Exception:
                kelimeler = []
        yol = _yerel(film)
        if not kelimeler:
            kelimeler = transkript(yol, S.CIKTI / f"{iid}_transkript2.json")
        if fk.SAHTE and not kelimeler:   # sahte modda örnek kelimeler: altyazı yolu da sınansın
            kelimeler = [{"t0": 0.2, "t1": 0.6, "metin": "Dur!"}, {"t0": 0.6, "t1": 1.1, "metin": "Çantam!"},
                         {"t0": 1.3, "t1": 1.7, "metin": "Polisi"}, {"t0": 1.7, "t1": 1.95, "metin": "arıyorum."}]
        if not kelimeler:
            return [{"atlandi": True, "neden": "konuşma bulunamadı"}]
        g, y = BOYUT.get(adim.get("oran") or "9:16", (720, 1280))
        klasor = S.CIKTI / f"{iid}_altyazi"
        klasor.mkdir(exist_ok=True)
        bos = klasor / "bos.png"
        _altyazi_resmi([], 0, (255, 255, 255), g, y, bos)
        liste, imlec, n = ["ffconcat version 1.0"], 0.0, 0
        for oge in obekler(kelimeler):
            renk = RENKLER[_konusmaci(adim["plan"], ciz, oge[0]["t0"])]
            for i, w in enumerate(oge):
                bas = max(w["t0"], imlec)
                son = oge[i + 1]["t0"] if i + 1 < len(oge) else w["t1"] + 0.25
                if bas > imlec + 0.01:
                    liste += [f"file '{bos}'", f"duration {bas - imlec:.3f}"]
                f = klasor / f"a{n:04d}.png"
                n += 1
                _altyazi_resmi(oge, i, renk, g, y, f)
                liste += [f"file '{f}'", f"duration {max(0.05, son - bas):.3f}"]
                imlec = max(bas + 0.05, son)
        liste += [f"file '{bos}'", "duration 1.0", f"file '{bos}'"]
        (klasor / "liste.txt").write_text("\n".join(liste))
        hedef = S.CIKTI / f"{iid}_film.mp4"
        _ffmpeg("-i", yol, "-f", "concat", "-safe", "0", "-i", klasor / "liste.txt", "-filter_complex",
                "[1:v]format=rgba,fps=24[s];[0:v][s]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[v]",
                "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-crf", "18", "-c:a", "copy", "-movflags", "+faststart", hedef)
        shutil.rmtree(klasor, ignore_errors=True)
        return [_kayit(hedef, "video/mp4", altyazili=True)]
    try:
        return arka_planda(f"alt:{iid}:{len(ciktilar)}", is_)
    except Exception as e:   # noqa: BLE001
        return [{"atlandi": True, "hata": str(e)[:200]}]


def film_topla(iid, adim, ciktilar):
    """Teslim: altyazılı film (varsa) ana çıktı; temiz film, parçalar, kalite raporu yanında."""
    temiz = _ilk(ciktilar[adim["birlestir"]], "video")
    alt = _ilk(ciktilar[adim["altyazi"]], "video") if adim.get("altyazi") is not None else None
    rapor = _ilk(ciktilar[adim["kalite"]], "application/json")
    sonuc = [{**(alt or temiz), "film": True}]
    if alt:
        sonuc.append({**temiz, "film_temiz": True, "film": False})
    if rapor:
        sonuc.append({**rapor, "kalite": True})
    for k, (a, n) in enumerate(adim["parcalar"]):
        v = alt_cikti(ciktilar[a], n, "video")
        if v:
            sonuc.append({"yol": v["yol"], "tip": v["tip"], "sahne": k, **({"draft_id": v["draft_id"]} if v.get("draft_id") else {})})
    return sonuc


S.YEREL_ISLEMLER["kelime_altyazi"] = kelime_altyazi
S.YEREL_ISLEMLER["film_topla"] = film_topla


# ---------------- Adım 5: plan metin denetimi (abonelik, ücretsiz, çizmeden önce) ----------------
PLAN_DENETIM_TALIMATI = """You review a short-film plan BEFORE anything is drawn or paid for. Find problems that will make
the video model fail or the story confusing: two people speaking in the same shot; a line whose speaker's face is not
visible; more than 2 speakers in one part; a part longer than its shots can fill or shots with impossible action for
one generation (complex choreography); a character, prop or place that changes look between parts; a part marked
"devam" that is in a different place/time than the previous one; the first second of part 1 not showing the hook; a
part ending without any open question; camera crossing the action line; anything physically impossible.
Also check the LOGIC rules: a part without "durum" or whose shots contradict the state left by the previous part (a
toppled table standing again, a fled place re-entered); negative wording ("no", "empty", "without") in kare/durum/aksiyon;
counts like "exactly three" instead of named people; a weapon or prop that appears and has no fate; armed enemies who
neither act nor have a reason; more than one physical action in a shot; a shot that does not say where its subject is.
Return ONLY JSON: {"sorunlar": [{"sahne": <part number from 1>, "sorun": "simple Turkish", "oneri": "simple Turkish fix"}],
"puan": <1-10 how ready the plan is>, "genel": "one Turkish sentence"}"""


@router.post("/api/film/plan-denetle")
def plan_denetle(govde: dict):
    import abonelik
    plan = govde.get("plan") or {}
    if not plan.get("sahneler"):
        raise HTTPException(400, "Önce sahneleri oluştur.")
    if abonelik.kaynak() != "abonelik":
        raise HTTPException(400, "Plan denetimi için Ayarlar'da 'Aboneliğimden' seçili olmalı (ücretsiz).")
    sahte = json.dumps({"sorunlar": [{"sahne": 1, "sorun": "Sahte: ilk saniyede kanca görünmüyor.", "oneri": "Olayın ortasında aç."}],
                        "puan": 7, "genel": "Sahte plan denetimi."}, ensure_ascii=False)
    ozet = {k: plan.get(k) for k in ("baslik", "kanca", "oyuncular", "mekanlar", "esyalar")}
    ozet["sahneler"] = [{k: s.get(k) for k in ("ozet", "mekan", "sure", "devam", "yerlesim", "durum", "kare", "cekimler", "merak", "flashback")}
                        for s in plan["sahneler"]]
    sec = abonelik.secim()
    r = abonelik.sor(PLAN_DENETIM_TALIMATI, [{"rol": "user", "metin": json.dumps(ozet, ensure_ascii=False), "gorseller": []}],
                     sec["saglayici"], "sonnet" if sec["saglayici"] == "claude" else sec["model"], sahte=lambda: sahte, zaman=180)
    m = re.search(r"\{.*\}", r["metin"] or "", re.S)
    try:
        j = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        raise HTTPException(502, "Denetim cevabı okunamadı; tekrar dene.")
    sorunlar = []
    for x in j.get("sorunlar") or []:
        try:
            n = int(x.get("sahne")) - 1
        except (TypeError, ValueError):
            continue
        if 0 <= n < len(plan["sahneler"]):
            sorunlar.append({"sahne": n, "sahne_id": plan["sahneler"][n].get("id"), "sorun": str(x.get("sorun") or ""), "oneri": str(x.get("oneri") or "")})
    try:
        puan = max(1, min(10, int(j.get("puan") or 0))) or None
    except (TypeError, ValueError):
        puan = None
    return {"sorunlar": mantik_denetle(plan) + sorunlar, "puan": puan, "genel": str(j.get("genel") or "")}


@router.post("/api/film/prompt-onizleme")
def prompt_onizleme(govde: dict):
    """Bir parçanın Seedance'e gidecek tam istemi ve referans listesi (ücretsiz; arayüzde 'Yapay zekâya giden tarif')."""
    plan = govde.get("plan") or {}
    k = int(govde.get("sahne") or 0)
    if not (0 <= k < len(plan.get("sahneler") or [])):
        raise HTTPException(400, "Böyle bir parça yok.")
    ayar = {"kalite": govde.get("kalite") or "hizli", "oran": govde.get("oran") or "9:16", "ses_yolu": govde.get("ses_yolu") or "a"}
    s = plan["sahneler"][k]
    devam = ("@devam.video", "@devam.gorsel") if s.get("devam") and k else None
    a = seedance_girdisi(plan, s, (govde.get("kareler") or [None] * (k + 1))[k] or "/veri/kare.png", govde.get("karakterler") or [], ayar, devam)
    return {"prompt": a["girdi"]["prompt"], "gorseller": a["girdi"]["image_urls"], "sesler": a["girdi"].get("audio_urls") or [],
            "endpoint": a["endpoint"], "sorunlar": _istem_sorunlari(plan, k, a)}


# ---------------- Adım 5: kendini denetleyen kareler ----------------
KUSUR_KARE = ("Real photographic imperfection: natural skin texture with pores, slight asymmetry, everyday wear on clothes and "
              "objects, light only from visible physical sources. Not airbrushed.")
KARE_DENETIM_TALIMATI = """You check ONE drawn first frame of a film shot against its description BEFORE it is animated.
Fail it only for clear defects: wrong number of people (extra or missing), a duplicated person, a headless or faceless
body, a saved character (@Name) who clearly does not look like their identity photos (attached after the frame), mangled
hands or faces, any text/captions/labels, a collage or split screen, or the description's key facts contradicted (who
is where, left/right, what they hold, place, light). Small style differences are fine.
Return ONLY JSON: {"gecti": true or false, "sorun": "short Turkish", "duzeltme": "English: exactly what to change when redrawing"}"""


def _gorsel_bul(ciktilar, kaynaklar):
    for a in kaynaklar:
        if a is None or a >= len(ciktilar):
            continue
        g = _ilk(ciktilar[a], "image")
        if g:
            return g
    return None


def kare_denetle(iid, adim, ciktilar):
    onceki = adim.get("onceki")
    if onceki is not None and any(d.get("gecti") for d in ciktilar[onceki]):
        g = _gorsel_bul(ciktilar, [onceki])
        return [g, {"tip": "text/plain", "metin": "", "gecti": True}]
    g = _gorsel_bul(ciktilar, adim["kaynaklar"])
    if not g:
        raise RuntimeError("Denetlenecek kare yok.")

    def is_():
        import abonelik
        ilk_tur = onceki is None
        if fk.SAHTE:
            gecti = not ("SAHTE_KUSUR" in adim.get("tarif", "") and ilk_tur)
            return {"gecti": gecti, "sorun": "" if gecti else "Sahte: fazladan kişi var.",
                    "duzeltme": "" if gecti else "Remove the extra person on the right."}
        if abonelik.kaynak() != "abonelik":
            return {"gecti": True, "sorun": "", "duzeltme": ""}
        gorseller, metin = [g["yol"]], [f"Image 1: the frame. Description: {adim.get('tarif', '')}",
                                         f"Positions: {adim.get('yerlesim') or '-'}"]
        for kid in (adim.get("karakterler") or [])[:3]:
            try:
                k = S._karakter_oku(kid)
            except HTTPException:
                continue
            if k["gorseller"]:
                gorseller.append(k["gorseller"][0])
                metin.append(f"Image {len(gorseller)}: identity photo of @{S.etiket_adi(k['ad'])}.")
        sec = abonelik.secim()
        r = abonelik.sor(KARE_DENETIM_TALIMATI, [{"rol": "user", "metin": "\n".join(metin), "gorseller": gorseller}],
                         sec["saglayici"], "sonnet" if sec["saglayici"] == "claude" else sec["model"], zaman=180)
        m = re.search(r"\{.*\}", r["metin"] or "", re.S)
        return json.loads(m.group(0)) if m else {"gecti": True}
    try:
        j = arka_planda(f"kd:{iid}:{len(ciktilar)}", is_)
    except Exception as e:   # noqa: BLE001  denetim yapılamadıysa kare geçer (film durmasın)
        j = {"gecti": True, "sorun": f"denetlenemedi: {str(e)[:80]}"}
    if j is None:
        return None
    gecti = bool(j.get("gecti", True)) or not str(j.get("duzeltme") or "").strip()
    return [{**g, "denetim": True}, {"tip": "text/plain", "metin": str(j.get("duzeltme") or "")[:600], "gecti": gecti,
                                     "sorun": str(j.get("sorun") or "")[:200]}]


def kare_sec(iid, adim, ciktilar):
    g = _gorsel_bul(ciktilar, adim["kaynaklar"])
    if not g:
        raise RuntimeError("Sahnenin karesi yok.")
    return [{k: v for k, v in g.items() if k != "denetim"} | {"sahne": adim.get("sahne")}]


S.YEREL_ISLEMLER["kare_denetle"] = kare_denetle
S.YEREL_ISLEMLER["kare_sec"] = kare_sec

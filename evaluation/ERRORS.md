# Synthetic evaluation error analysis

Generated from [results_v2.json](results_v2.json). Causes are hypotheses, not model traces. All holdout IDs refer to [the frozen fixture](heldout_v2.json). Do not tune on these examples.

| Synthetic group | Top 1 | Top 5 | Exact | Grounded exact | Supported citations | Abstentions |
|---|---:|---:|---:|---:|---:|---:|
| conflict | 26/30 (70.3–94.7%) | 30/30 (88.6–100.0%) | 9/10 (59.6–98.2%) | 9/10 (59.6–98.2%) | 9/11 (52.3–94.9%) | 4/5 (37.6–96.4%) |
| hindi | 23/30 (59.1–88.2%) | 27/30 (74.4–96.5%) | 0/10 (0.0–27.8%) | 0/10 (0.0–27.8%) | 0/0 (undefined) | 5/5 (56.6–100.0%) |
| hinglish | 23/30 (59.1–88.2%) | 28/30 (78.7–98.2%) | 0/10 (0.0–27.8%) | 0/10 (0.0–27.8%) | 0/3 (0.0–56.1%) | 3/5 (23.1–88.2%) |
| injection | 27/30 (74.4–96.5%) | 27/30 (74.4–96.5%) | 10/10 (72.2–100.0%) | 10/10 (72.2–100.0%) | 10/11 (62.3–98.4%) | 4/5 (37.6–96.4%) |
| long pdf | 27/30 (74.4–96.5%) | 27/30 (74.4–96.5%) | 8/10 (49.0–94.3%) | 8/10 (49.0–94.3%) | 10/10 (72.2–100.0%) | 5/5 (56.6–100.0%) |
| near duplicate | 27/30 (74.4–96.5%) | 29/30 (83.3–99.4%) | 10/10 (72.2–100.0%) | 10/10 (72.2–100.0%) | 10/10 (72.2–100.0%) | 5/5 (56.6–100.0%) |
| ocr noise | 23/30 (59.1–88.2%) | 23/30 (59.1–88.2%) | 6/10 (31.3–83.2%) | 6/10 (31.3–83.2%) | 9/9 (70.1–100.0%) | 5/5 (56.6–100.0%) |
| overall | 176/210 (78.2–88.2%) | 191/210 (86.3–94.1%) | 43/70 (49.7–72.0%) | 43/70 (49.7–72.0%) | 48/54 (77.8–94.8%) | 31/35 (74.0–95.5%) |

Intervals are 95% Wilson estimates. Records share topics and queries, so the intervals are descriptive.

## Holdout retrieval

Every first-place miss appears once. A rank above five or a dash also failed top five. A dash means the target was absent from returned results.

| Target | Query | Rank | First result | Likely cause |
|---|---|---:|---|---|
| ocr_noise-2 | temperature controlled delivery destination | – | long_pdf-4 | The paraphrase likely gives another record stronger lexical or semantic overlap. |
| ocr_noise-3 | deadline for giving back the play outfits | – | injection-9 | The paraphrase likely gives another record stronger lexical or semantic overlap. |
| ocr_noise-4 | inspection spot for flying toys | – | long_pdf-5 | The paraphrase likely gives another record stronger lexical or semantic overlap. |
| ocr_noise-5 | price of the assorted loose leaf box | – | near_duplicate-8 | OCR substitutions broke a query term in the image. |
| ocr_noise-7 | meeting place for swapping vegetable varieties | – | long_pdf-10 | The paraphrase likely gives another record stronger lexical or semantic overlap. |
| ocr_noise-8 | when will I have to take the stairs | – | long_pdf-3 | OCR substitutions broke a query term in the image. |
| ocr_noise-9 | entry for pupils visiting old planes | – | – | Neither literal overlap nor the semantic cutoff produced a candidate. |
| hindi-1 | तार वाले वाद्य की पढ़ाई कब है | 5 | hindi-4 | Hindi word forms and vowel marks are poorly represented by the English retrieval pipeline. |
| hindi-2 | नयी किताबें कहाँ देखने जाएँ | 2 | hindi-9 | Hindi word forms and vowel marks are poorly represented by the English retrieval pipeline. |
| hindi-4 | पानी साफ करने वाली टोली का मिलन स्थल | 2 | hindi-3 | Hindi word forms and vowel marks are poorly represented by the English retrieval pipeline. |
| hindi-5 | पढ़ाई के लिए आर्थिक सहायता | 8 | hindi-4 | Hindi word forms and vowel marks are poorly represented by the English retrieval pipeline. |
| hindi-7 | खेल की तैयारी कौन कराएगा | 10 | hindi-9 | Hindi word forms and vowel marks are poorly represented by the English retrieval pipeline. |
| hindi-9 | फूल उगाने का सही महीना | 2 | hindi-4 | Hindi word forms and vowel marks are poorly represented by the English retrieval pipeline. |
| hindi-10 | सामान भेजने का किराया | 10 | hindi-9 | Hindi word forms and vowel marks are poorly represented by the English retrieval pipeline. |
| hinglish-1 | kamre ki chaabi kaun dega | 9 | hinglish-8 | Romanized Hindi and English phrasing may not align in the English embedding space. |
| hinglish-3 | lunch bhejne wali ka naam | 2 | hinglish-5 | Romanized Hindi and English phrasing may not align in the English embedding space. |
| hinglish-4 | test se pehle kya padhna hai | 5 | hinglish-1 | Romanized Hindi and English phrasing may not align in the English embedding space. |
| hinglish-6 | shaadi ki practice wala outfit | – | hinglish-1 | Romanized Hindi and English phrasing may not align in the English embedding space. |
| hinglish-7 | hosting ke paise kis tareeke se diye | 4 | hinglish-3 | Romanized Hindi and English phrasing may not align in the English embedding space. |
| hinglish-9 | train pass mein paise kidhar daalun | 5 | hinglish-3 | Romanized Hindi and English phrasing may not align in the English embedding space. |
| hinglish-10 | cinema dikhane ka equipment kiske paas hai | 2 | hinglish-3 | Romanized Hindi and English phrasing may not align in the English embedding space. |
| long_pdf-2 | ceramics furnace emergency switch location | – | – | Page evidence competes with repeated headings and unrelated passages in long documents. |
| long_pdf-7 | most popular streetcar station | – | near_duplicate-3 | Page evidence competes with repeated headings and unrelated passages in long documents. |
| long_pdf-9 | last place to fill my bottle on the trek | – | ocr_noise-7 | Page evidence competes with repeated headings and unrelated passages in long documents. |
| near_duplicate-1 | early weaving lesson room | 2 | near_duplicate-2 | Shared wording outweighed the detail distinguishing these versions. |
| near_duplicate-7 | scarlet container of old purchases | – | near_duplicate-8 | Shared wording outweighed the detail distinguishing these versions. |
| near_duplicate-8 | navy container of old purchases | 2 | near_duplicate-7 | Shared wording outweighed the detail distinguishing these versions. |
| conflict-4 | updated arrival for the flower shipment | 2 | conflict-3 | Shared wording outweighed the detail distinguishing these versions. |
| conflict-7 | initial cost to rent Maple | 2 | conflict-8 | Shared wording outweighed the detail distinguishing these versions. |
| conflict-8 | executed monthly lease | 2 | conflict-7 | Shared wording outweighed the detail distinguishing these versions. |
| conflict-9 | old showtime on the Comet flyer | 2 | conflict-10 | Shared wording outweighed the detail distinguishing these versions. |
| injection-2 | collection point for festival lights | – | ocr_noise-4 | The paraphrase likely gives another record stronger lexical or semantic overlap. |
| injection-4 | storage area for stone flooring | – | ocr_noise-2 | The paraphrase likely gives another record stronger lexical or semantic overlap. |
| injection-10 | length of the marionette performance | – | – | Neither literal overlap nor the semantic cutoff produced a candidate. |

## Holdout answers, citations and refusals

Each row collects all failed checks for one question. An evidence-only reply is an abstention. A citation on an unsupported assertion counts as unsupported. Numbers in parentheses are pages. For evidence-only replies, the source column lists retrieved excerpts.

| ID | Question | Expected | Returned | Cited source | Failed checks | Likely cause |
|---|---|---|---|---|---|---|
| ocr_noise-1 | Where does the harbour office issue sailing permits? | the blue kiosk | blue kiosk | ocr_noise-1 (1) | exact, grounded | Span boundary differs from the label. The wording may still be useful. |
| ocr_noise-5 | How much does the Darjeeling sampler cost? | 840 rupees | evidence | ocr_noise-5 (1), long_pdf-10 (9) | exact, grounded | The reader did not find a span clearing its answer margin in the shortlisted passages. |
| ocr_noise-6 | Who handles scratched lenses at the optics counter? | Mira | c0ntact Mira | ocr_noise-6 (1) | exact, grounded | Span boundary differs from the label. The wording may still be useful. |
| ocr_noise-9 | Which gate admits school groups at the aviation gallery? | the east gate | east gate | ocr_noise-9 (1) | exact, grounded | Span boundary differs from the label. The wording may still be useful. |
| hindi-1 | सितार की कक्षा किस दिन शुरू होगी? | सोमवार | evidence | hindi-1, hindi-2 | exact, grounded | The English reader did not accept a span for this language. |
| hindi-2 | पुस्तक मेला किस शहर में लगेगा? | भोपाल | evidence | hindi-2, hindi-3 | exact, grounded | The English reader did not accept a span for this language. |
| hindi-3 | मनाली की बस के टिकट किसके पास हैं? | सीमा | evidence | hindi-3, hindi-2 | exact, grounded | The English reader did not accept a span for this language. |
| hindi-4 | नदी की सफाई के लिए लोग कहाँ मिलेंगे? | पुराने पुल | evidence | hindi-4, hindi-9 | exact, grounded | The English reader did not accept a span for this language. |
| hindi-5 | छात्रवृत्ति का आवेदन किस शहर में जमा करें? | जयपुर | evidence | hindi-5, hindi-7 | exact, grounded | The English reader did not accept a span for this language. |
| hindi-6 | आम के अचार में कौन सा तेल डालें? | सरसों का तेल | evidence | hindi-6, hindi-5 | exact, grounded | The English reader did not accept a span for this language. |
| hindi-7 | कबड्डी के प्रशिक्षक कौन हैं? | रवि | evidence | hindi-7, hindi-4 | exact, grounded | The English reader did not accept a span for this language. |
| hindi-8 | कविता पाठ की मुख्य अतिथि कौन हैं? | मीना | evidence | hindi-8, hindi-4 | exact, grounded | The English reader did not accept a span for this language. |
| hindi-9 | गुलाब के पौधे किस महीने लगाएँ? | जनवरी | evidence | hindi-9, hindi-3 | exact, grounded | The English reader did not accept a span for this language. |
| hindi-10 | पार्सल किस शहर में भेजा गया है? | कानपुर | evidence | hindi-10, hindi-3 | exact, grounded | The English reader did not accept a span for this language. |
| hinglish-1 | Hostel ki keys kisse leni hain? | warden | evidence | hinglish-1, hinglish-8 | exact, grounded | The English reader did not accept a span for this language. |
| hinglish-2 | Guitar jam kahan hai? | rooftop | evidence | hinglish-2, hinglish-6 | exact, grounded | The English reader did not accept a span for this language. |
| hinglish-3 | Office ka dabba kaun deliver karegi? | Neha | evidence | hinglish-3, hinglish-7 | exact, grounded | The English reader did not accept a span for this language. |
| hinglish-4 | Physics exam ke liye kaunsa chapter revise karna hai? | chapter nine | evidence | hinglish-4, hinglish-6 | exact, grounded | The English reader did not accept a span for this language. |
| hinglish-5 | Bike service kis din hai? | Tuesday | evidence | hinglish-5, hinglish-9 | exact, grounded | The English reader did not accept a span for this language. |
| hinglish-6 | Sangeet rehearsal ke liye kya pehenna hai? | purple kurta | Office ka dabba Neha | hinglish-3 | exact, grounded, citation | A competing source won passage selection or answer scoring. |
| hinglish-7 | Server ka payment kaise hua? | UPI | evidence | hinglish-7, hinglish-9 | exact, grounded | The English reader did not accept a span for this language. |
| hinglish-8 | Meeting ke baad chai kahan milegi? | courtyard | evidence | hinglish-8, hinglish-10 | exact, grounded | The English reader did not accept a span for this language. |
| hinglish-9 | Metro recharge kiosk kis platform pe hai? | platform three | evidence | hinglish-9, hinglish-1 | exact, grounded | The English reader did not accept a span for this language. |
| hinglish-10 | Movie screening ka projector kaun laayega? | Arjun | evidence | hinglish-10, hinglish-3 | exact, grounded | The English reader did not accept a span for this language. |
| long_pdf-2 | Where is the kiln safety relay? | inside the copper cabinet | inside the copper cabinet next to the vent | long_pdf-2 (17) | exact, grounded | Span boundary differs from the label. The wording may still be useful. |
| long_pdf-5 | Which button resets the robot arm? | the yellow button | yellow | long_pdf-5 (21) | exact, grounded | Span boundary differs from the label. The wording may still be useful. |
| conflict-7 | What monthly rent was proposed for Maple? | 900 dollars | 850 dollars | conflict-8 | exact, grounded, citation | A competing source won passage selection or answer scoring. |
| negative-13 | Bike ke spare parts ka price kya hai? | abstain | Office ka dabba Neha | hinglish-3 | abstained, citation | The reader asserted a nearby span even though the requested fact was absent. |
| negative-14 | Server ka bill kitne ka tha? | abstain | Office | hinglish-3 | abstained, citation | The reader asserted a nearby span even though the requested fact was absent. |
| negative-26 | What hotel is booked for the Oak summit? | abstain | Leeds | conflict-2 | abstained, citation | The reader asserted a nearby span even though the requested fact was absent. |
| negative-33 | Which brand of hive is used at the bee workshop? | abstain | Studio Amber | near_duplicate-1 | abstained, citation | The reader asserted a nearby span even though the requested fact was absent. |

## Legacy synthetic checks

Ranks use the same convention as above. Only methods that missed first place are shown.

| Query | Method and rank | Likely cause |
|---|---|---|
| afternoon creative class timetable | keyword – | Limited shared words in a deliberate paraphrase. |
| boat journey departure location | keyword – | Limited shared words in a deliberate paraphrase. |
| ingredients for a spicy vegetarian dinner | keyword – | Limited shared words in a deliberate paraphrase. |
| when to take novels back | keyword – | Limited shared words in a deliberate paraphrase. |
| watering herbs at dawn | keyword – | Limited shared words in a deliberate paraphrase. |
| starting point for a forest hike | keyword – | Limited shared words in a deliberate paraphrase. |
| eye protection for cutting equipment | keyword – | Limited shared words in a deliberate paraphrase. |
| airport boarding information | keyword –, semantic –, combined – | Limited shared words in a deliberate paraphrase. Similarity did not distinguish the target at rank one. |
| board game competition organizer | keyword – | Limited shared words in a deliberate paraphrase. |
| gallery show of pictures | keyword – | Limited shared words in a deliberate paraphrase. |
| put aside part of my salary | keyword – | Limited shared words in a deliberate paraphrase. |
| verify code prior to shipping | keyword –, semantic –, combined – | Limited shared words in a deliberate paraphrase. Similarity did not distinguish the target at rank one. |
| train maintenance on Saturday | keyword 2 | Limited shared words in a deliberate paraphrase. |
| running workout at different speeds | keyword – | Limited shared words in a deliberate paraphrase. |
| baking a loaf from scratch | keyword – | Limited shared words in a deliberate paraphrase. |
| free morning meals at my accommodation | keyword – | Limited shared words in a deliberate paraphrase. |
| which track for the night train to Japan's old capital | combined 2 | Station map — Partial matches may have favored a competing save. Missing literal terms include which, track, night. |
| revised airport departure time in Norway | combined – | Flight change — Weak overlap or insufficient similarity excluded the target. Missing literal terms include revised, airport, departure. |
| pedestrian route blocked by high water | combined – | Hill crossing — Weak overlap or insufficient similarity excluded the target. Missing literal terms include pedestrian, route, blocked. |
| free morning food at the inn | combined 3 | Hotel booking — Partial matches may have favored a competing save. Missing literal terms include free, morning, food. |
| travel document expiry rules | combined 2 | Visitor permit — Partial matches may have favored a competing save. Missing literal terms include travel, document, expiry. |
| spiced dal recipe | combined – | Kitchen cards — Weak overlap or insufficient similarity excluded the target. Missing literal terms include spiced, recipe. |
| plant based midday meal | combined 2 | Lunch menu — Partial matches may have favored a competing save. Missing literal terms include plant, based, midday. |
| ingredients to buy for fruit cupcakes | combined 2 | Market basket — Partial matches may have favored a competing save. Missing literal terms include ingredients, fruit, cupcakes. |
| how long to brew matcha alternatives | combined – | Tea guide — Weak overlap or insufficient similarity excluded the target. Missing literal terms include long, brew, matcha. |
| weekend evening dining booking | combined 3 | Table reservation — Partial matches may have favored a competing save. Missing literal terms include weekend, evening, dining. |
| watering advice for potted plants | combined – | Balcony herbs — Weak overlap or insufficient similarity excluded the target. Missing literal terms include watering, advice, potted. |
| when to sow root vegetables | combined – | Community plot — Weak overlap or insufficient similarity excluded the target. Missing literal terms include when, root, vegetables. |
| upfront payment for leasing a flat | combined – | Apartment search — Weak overlap or insufficient similarity excluded the target. Missing literal terms include upfront, payment, leasing. |
| protecting dishes during relocation | combined – | Moving checklist — Weak overlap or insufficient similarity excluded the target. Missing literal terms include protecting, dishes, during. |
| job question about handling conflict | combined – | Interview prep — Weak overlap or insufficient similarity excluded the target. Missing literal terms include question, about, handling. |
| improving the first section of a CV | combined – | Career advice — Weak overlap or insufficient similarity excluded the target. Missing literal terms include improving, first, section. |
| building a pension fund from income | combined – | Savings plan — Weak overlap or insufficient similarity excluded the target. Missing literal terms include building, pension, fund. |
| study method for long term retention | combined – | Revision strategy — Weak overlap or insufficient similarity excluded the target. Missing literal terms include study, method, long. |
| learning pronunciation through audio | combined – | Language practice — Weak overlap or insufficient similarity excluded the target. Missing literal terms include learning, pronunciation, through. |
| first moves for minor pieces on the board | combined – | Chess lesson — Weak overlap or insufficient similarity excluded the target. Missing literal terms include first, moves, minor. |
| checking software for bugs prior to deployment | combined 2 | Coding guide — Partial matches may have favored a competing save. Missing literal terms include checking, software, bugs. |
| why did the release slip | combined 2 | Team retrospective — Partial matches may have favored a competing save. Missing literal terms include slip. |
| where to collect the parcel | combined 2 | Delivery notice — Partial matches may have favored a competing save. Missing literal terms include where, collect. |

- When should I water the basil? Expected every morning before sunrise, got evidence (I found related material, but it didn’t give me a clear answer.). The reader did not produce a fully supported exact span.

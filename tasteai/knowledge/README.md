# Regional food reference pilot

This offline snapshot describes six fresh preparations served without sides. All six await human review. The records can support comparisons of published descriptions and ingredients. They provide no outlet, availability, cross-contact, delivery texture, nutrition or current price evidence.

## Inspect and validate

From the repository root, with the application dependencies installed, run

```sh
python -m tasteai.knowledge
python -m tasteai.knowledge --show p02
python -m tasteai.knowledge --show "గోబీ 65" --check "Gobi 65 no deep frying without egg"
python -m unittest tasteai.tests.test_food_knowledge tasteai.tests.test_reference_screening
```

The first command validates the entire snapshot and prints counts. The second prints one formulation, its ingredient paths, sources and sensory bands. The third inspects both variants. Deep frying blocks the first, and incomplete egg evidence blocks the second. A pending review always leaves `recipe_eligible` false, even with an empty list of blockers. The check uses the existing request parser and its supported mandatory fields. Exact multilingual lookups do not imply general Telugu sentence understanding.

## Opt-in regional candidate

Version 1.1.0 extends the frozen 1.0.0 pilot with four pending preparations. To inspect it offline, use

```sh
python -m tasteai.knowledge --directory tasteai/knowledge/candidate
python -m tasteai.knowledge --directory tasteai/knowledge/candidate --show Pesarattu --check "Pesarattu with green gram without onion"
python -m tasteai.knowledge --directory tasteai/knowledge/candidate --show p10 --check "Gunta Ponganalu with no deep frying"
```

In Python, use `catalog = load(CANDIDATE)`, then `parse_intent(query, catalog=catalog)` and `screen(catalog, key, intent)` with that same object. A dish lookup returns both Pesarattu variants. An indexed preparation name such as `ulli pesarattu` selects only the onion variant. A successful structural check still requires an accepted review. The application keeps the original pilot vocabulary and separate demo catalog.

| ID | Selected evidence | Limits |
|---|---|---|
| p07, p08 | [Dassana Amit](https://www.vegrecipesofindia.com/moong-dal-dosa-pesarattu-a-cripsy-dosa-made-from-moong-dal/) describes an immediately used, soaked whole green gram batter with optional rice. Both selections include rice. Both use paper towel application and the oil option throughout. [Nandita Iyer](https://www.saffrontrail.com/pesarattu/) identifies sunflower as a suitable griddle oil. | Sunflower is a curated choice. No ghee, cut-onion pan rub, corrective flour, hing, filling or sides. Only p08 adds chopped onion on the griddle. The plain version has no onion in the batter, seasoning or garnish. No shared-kitchen assurance. |
| p09 | [Swasthi Shreekanth](https://www.indianhealthyrecipes.com/andhra-special-crispy-punugulu-punukkulu-urad-dal-bonda/) gives a from-scratch rice and urad option. Select fermentation, ginger, onion and deep frying. | No corrective thickener. Frying oil source unresolved. The instant version and other pulse bases are separate. |
| p10 | [Samatha J, TV9 Telugu](https://tv9telugu.com/photo-gallery/gunta-ponganalu-recipe-easy-homemade-breakfast-in-10-mins-1946040.html) lists dosa batter, carrot, onion, green chilli, salt and oil in mould wells. | Batter constituents, fermentation, earlier cooking and oil source are unresolved. The visible stage cannot prove absence of earlier frying or tempering. |

The `oiled_mould` stage prevents a blanket no-frying claim. With complete method evidence it can meet a no-deep-frying constraint if no other stage involves deep frying. Incomplete methods block both restrictions. A mould supplies no evidence of lower oiliness, an oil-free formulation or a specific sensory band. Shallow frying cannot be inferred from the pan shape. Unrecognized mandatory methods require clarification.

Schema 1.1 stores additions only in `candidate/`. The loader reads the packaged pilot first and appends candidate families, dishes, sources and rows. Parent selection is fixed to the packaged pilot. Each candidate count and SHA-256 covers the combined pilot and addition JSONL stream in that order, UTF-8 with LF endings including both final newlines. Alias and ingredient graph validation run on the combined snapshot. Edit only the additions. The standalone instructions below describe schema 1.0.

## Batch 2 • opt-in 1.2.0

```sh
python -m tasteai.knowledge --directory tasteai/knowledge/candidate_1_2
python -m tasteai.knowledge --directory tasteai/knowledge/candidate_1_2 --show "మినప గారెలు" --check "Onion-free Garelu"
python -m unittest tasteai.tests.test_regional_batch_two
```

Use `load(BATCH2)` and supply that catalog to both parsing and screening. The fixed order is packaged pilot → packaged 1.1.0 → selected 1.2.0 directory. Every layer has cumulative counts and SHA-256 digests for the two LF-normalized JSONL streams. Only the additions are stored in the new directory. Each layer must name the preceding release. No manifest provides a filesystem path. Select `load(CANDIDATE)` to reproduce 1.1.0 or `load()` to return to the default. No application settings, database or discovery index change.

The release contains 78 ingredient identities, 135 indexed spellings and 15 pending formulations. The manifest adds scoped terminology to inherited ingredients without rewriting their definitions. A source's `applies_to` identifies the supported subjects. A recipe supplies the selected branch and method evidence. Component locators distinguish explicit ingredients from editorial choices. Terminology sources support names only. Source rights record the use of links and independently worded facts. They grant no license to republish a recipe or its media.

| Preparation | Selected evidence and boundaries |
|---|---|
| p11 Sarva Pindi | Usha Rao's pressed dough uses soaked roasted peanuts, sesame and green onion in the herb substitution. Chana dal is an alternate route. The oil on the pan and sheet is unspecified. |
| p12 Pesara Punukulu | Vismai Food's whole green gram branch uses soda and direct frying. Ginger appears in the method but is missing from the fritter list. Keep it unresolved. Urad in the separate chutney does not establish urad in the fritter. |
| p13 Fermented Rice Idli | Dassana Amit's rice option uses idli rice, whole hulled urad, poha and fenugreek. The batter is fermented. The mould oil has no named source. This record cannot establish an oil-free option. |
| p14 Plain Urad Garelu | Swasthi Shreekanth's plain branch uses whole skinned urad. Select refined coconut oil following her dated reply. This specific ingredient choice applies only to this ring. |
| p15 Masala Vada | Shreekanth's deep-fried chana dal version retains onion, mint and the named spices. The linked paste uses coconut oil. Frying oil remains unresolved. Keep the cinnamon aroma qualitative. |

Methods are recorded from the stated inputs to serving. `ground` is a preparation step. `pan_cooked` describes the pressed dough in an oiled pan. Like oiled wells, it blocks a blanket no-frying request. A no-deep-frying check requires complete stage evidence. Steam alone cannot establish absence of oil. A mandatory fermentation check needs explicit stage evidence. Published crispness without a specified surface stays in the scope note. None of these descriptions supplies a measured band.

An ingredient path can establish a botanical source without identifying a more specific form. Peanut and sesame oils are indexed separately from their source seeds. The broad plant identity does not prove oil use. For partial compositions a missing path remains unknown, even when a particular option was omitted. These checks cannot certify allergen safety.

## Batch 3 • opt-in 1.3.0

```sh
python -m tasteai.knowledge --directory tasteai/knowledge/candidate_1_3
python -m tasteai.knowledge --directory tasteai/knowledge/candidate_1_3 --show "MLA Pesarattu" --check "Pesarattu without wheat"
python -m tasteai.knowledge --directory tasteai/knowledge/candidate_1_3 --show "పులిహోర" --check "Pulihora without tamarind"
python -m unittest tasteai.tests.test_regional_batch_three
```

Use `load(BATCH3)` for offline parsing and screening. The loader checks the packaged 1.0.0, 1.1.0 and 1.2.0 ancestors in order, then appends the two 1.3.0 JSONL files. Each manifest pins its parent and cumulative counts and digests. Alias additions accumulate per release. To inspect an earlier snapshot, pass its directory or omit the argument for the pilot. No database migration or live catalog switch is involved.

A search term can name a group of distinct dishes. The manifest lists those IDs in `dish_queries`. Widening a previous alias requires its original ID in `extends` and in the new set. Canonical names and preparation aliases remain exclusive. For example, generic Idli covers two dishes, Rava Idli selects d13 and Plain Idli selects d10. Telugu and Romanized labels apply to these selections only.

| ID | Selected formulation | Limits for screening |
|---|---|---|
| p16 | The existing Pesarattu dish gains an onion-topped crepe filled with tomato upma. The filling expands through semolina to wheat. | Outer and filling oils are unspecified. Omitted finishing ghee cannot establish a dairy exclusion. Turmeric and coriander differ between list and method. |
| p17 | Wheat semolina, yogurt, ghee, cashew, tempering, baking soda and steam. | Unidentified mould oil. Steaming coexists with earlier frying. The batter uses instant leavening. |
| p18 | Whole urad rings, deep frying, a water dip and tempered yogurt with split urad and garnishes. | Neither frying nor tempering oil is identified. Hing carrier is unresolved. The plain ring's oil is specific to p14. |
| p19 | Mustard paste, tamarind extract, sesame oil, peanuts and two temperings. | Hing appears only in the list and jaggery only in the method. |
| p20 | Samba rice, lemon zest and juice, sesame oil, peanuts, mustard and pulses. | Complete for this selection. Serrano colour is unspecified. Oil establishes sesame exposure without proving separate seeds. |
| p21 | Grated raw mango, cooked rice, roasted peanuts and cashews, hing and tempering. | Oil, hing carrier and earlier preparation of the rice and nuts remain unresolved. |

The [manifest](candidate_1_3/manifest.json) credits recipe and terminology sources. Component locators in the [preparations](candidate_1_3/preparations.jsonl) distinguish selected options from published facts. All 21 preparations remain pending. Descriptive observations supply no measured bands. An explicit similarity request gets clarification in discovery because the catalog cannot verify a comparison.

## Batch 4 • opt-in 1.4.0

~~~sh
python -m tasteai.knowledge --directory tasteai/knowledge/candidate_1_4
python -m tasteai.knowledge --directory tasteai/knowledge/candidate_1_4 --show "Biryani" --check "Vegetarian biryani without paneer"
~~~

Pass the same catalog from `load(BATCH4)` to parsing and screening. The loader verifies all five cumulative ingredient and preparation streams in order. It retains earlier query groups alongside the new family. Omit the directory to return to the pilot. Discovery still uses the pilot vocabulary.

The [manifest](candidate_1_4/manifest.json) credits each formulation and the terminology references. The [records](candidate_1_4/preparations.jsonl) scope fats to components and preserve cooking history before the covered dum and rest. A separate fried onion component differs from sautéed gravy onions. Unspecified frying depth blocks a no-deep-frying request. A spice blend with unknown constituents prevents confirmation of absence. Only the selected vegetable formulation has complete ingredient coverage among the three. Source comments on fragrance remain qualitative. All 24 preparations await review and lack offer prices.

## Pilot scope and attribution

| ID | Primary reference | Formulation and limits |
| --- | --- | --- |
| p01 | Tanvi Srivastava, [Chicken 65](https://sinfullyspicy.com/chicken-65/) | Dry, deep-fried, tempered. Chicken and yogurt are explicit. Sauce, blend, oil, vinegar and paste details are incomplete. |
| p02 | Uma Ramanujam, [Cauliflower 65](https://indiancurrytrail.com/cauliflower-65-gobi-65/) | Vegetarian fried example with lemon and chilli. The plant-only interpretation assumes the specific paste and frying oil choices below. |
| p03 | Sharmila Kingsly, [Baked Gobi 65](https://happietrio.com/baked-gobi-65-recipe-how-to-prepare/) | Fresh cauliflower, blanch and bake. Rice flour option. Oil and seasoning composition remain open. No texture or heat equivalence inferred. |
| p04, p05 | Kushi, [Indian Dosa](https://www.cookwithkushi.com/indian-dosa-recipe/) | Shared salted rice and urad batter with coconut oil. The source names both finishes. Softness describes the whole dosa. The precise soft finish technique and sensory difference need testing. |
| p06 | Dassana Amit, [Masala Dosa](https://www.vegrecipesofindia.com/masala-dosa-recipe-how-to-make-masala-dosa-recipe/) | Potato and onion filling, ghee for the shell, neutral oil for filling. Optional additions and sides excluded. Contains dairy. |

The selected p02 paste follows Dassana Amit’s [Ginger Garlic Paste](https://www.vegrecipesofindia.com/ginger-garlic-paste-recipe/) with sunflower oil. Her [Batata Vada](https://www.vegrecipesofindia.com/batata-vada-potato-bonda-aloo-vada/) oil note supports sunflower oil as a neutral option. The selections for p02 and p06 are editorial choices. Neither publisher is claimed to have evaluated these exact combinations.

[The manifest](pilot/manifest.json) records source URLs, credits, access dates, editions, subjects and use. Vismai Food, TV9 Telugu and Wiktionary contributors supply terminology pointers only. Romanized spellings are proposed search variants. A regional association describes usage and carries no exclusive origin claim.

Only original factual annotations, terms and source links are included. No permission to republish source material is assumed. Keep recipe text, instructions, quantities, images, site extracts and personal observations out of this snapshot. Review publisher terms before changing scope, including [Indian Curry Trail](https://indiancurrytrail.com/about/), [Cook with Kushi](https://www.cookwithkushi.com/frequently-asked-questions/) and [Dassana’s Veg Recipes](https://www.vegrecipesofindia.com/about/terms-and-conditions/). Report attribution or factual issues by preparation ID and revision through the repository issue tracker.

## Data contract

- [Typed records](schema.py) use stable family, dish and preparation keys. Preparation revision identifies the selected formulation. The primary source covers identity, form and stages. Component and sensory locators narrow each claim. Keep sources specific to their listed subjects.
- Ingredient IDs are stable dictionary keys. NFC and case folding preserve Telugu marks. Resolve full aliases before walking compound ingredients. An omitted option applies only to its path. Chana dal omitted from a filling can still be present in the batter.
- Use `includes` for actual constituents and `categories` for membership. Sunflower oil belongs to the vegetable oil category. A paste that lists vegetable oil as a constituent still has an unknown plant source, even if the frying oil is identified separately. Uncertainty follows each constituent through every level of a mixture.
- Complete coverage means the selected ingredient paths are accounted for at recipe level. A bare category, unresolved mix or uncertain coating prevents a complete designation. Unrecognized exclusions abstain. Only a complete selection may support an absence check. Egg and meat block vegetarian eligibility. Dairy and other animal products also block vegan eligibility. No allergy verdict is issued.
- A preparation under dispute cannot qualify. Keep synthetic fixtures, personal reports, estimates and AI suggestions outside shared claims. Ingredient policies and dietary labels are curated interpretations checked against the selected paths. Human review must verify the evidence itself.
- Prices use whole INR and distinguish unknown, synthetic, estimated, user-provided and observed amounts. Only observations with matching location, unit and date interval can return a current amount. Reference recipes accept only unknown prices. The USDA library remains independent.
- Loading builds an immutable in-memory index. No rows are written to the application database. Existing menu identities, demo history, feedback, profiles and private memory have no automatic link to these IDs.

## Sensory review

Assess chilli burn separately from temperature. Record sweetness, sourness (tanginess), saltiness, first surface fracture (crispiness), compression of the named part (softness) and residual mouth coating (oiliness). Continued fracture during chewing (crunchiness) and perceived richness are separate optional observations.

Use `absent` for no perception, `low` for slight, `moderate` for clear but intermediate, `high` for strong and `very_high` for very strong. For example, high exterior crispiness requires a pronounced surface fracture at first bite in the specified serving condition. `neutral` is an explicit neutral judgment outside that intensity scale. Leave unassessed bands `unknown`. Record a reason for `not_applicable`. Preserve disagreement as `conflicting` with distinct references and disputed status. A published adjective leaves intensity unknown. Absence of a sensation cannot prove ingredient absence.

Before accepting a revision, check the exact formulation, alternatives, preparation stages, serving state, terminology and source permissions. Use a separate permitted sensory assessment for a measured band. Record the component, preparation revision, serving conditions and decision reference. Seek independent assessments where possible. Keep private observations and identifiers out of the repository. Defer unresolved claims or mark disputes. A review reference is an audit pointer, not automated proof of sign-off.

## Updating a snapshot

1. Stage a separate copy of the three pilot files. Preserve stable IDs, advance changed preparation revisions and record the previous release as parent. Change the schema version for incompatible changes.
2. Write one UTF-8 JSON object per line. Update counts and SHA-256 fingerprints for both JSONL files using LF line endings including the final newline. From the staged directory, print the values with
   ```sh
   python -c "from pathlib import Path; import hashlib; print([(p.name, len(t.splitlines()), hashlib.sha256(t.encode()).hexdigest()) for p in sorted(Path('.').glob('*.jsonl')) for t in [p.read_text(encoding='utf-8')]])"
   ```
3. Run `python -m tasteai.knowledge --directory PATH_TO_STAGED_COPY` from the repository root. Resolve validation errors and review the claims and counts before committing the snapshot together. Failed loads never mutate an existing catalog. Use Git history for rollback after checking withdrawals and permissions.

# Two separate collections

The 1,000 synthetic Indian dishes include 394 vegan, 323 vegetarian, 21 egg and 262 non-vegetarian entries. Their prices and availability are fictional. See [provider provenance](../DATA_SOURCES.md).

The separate USDA FoodData Central Survey Foods collection includes 186 selected records from FNDDS 2017–18, released in October 2020. [USDA download](https://fdc.nal.usda.gov/download-datasets/) · [CC0 terms](https://fdc.nal.usda.gov/). Reference nutrients describe 100 g of the named food. Recipe component weights describe the source recipe. They do not establish restaurant portions, ingredient completeness or allergy safety.

Use the [archive](https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_survey_food_csv_2020-10-30.zip) with `python -m tasteai.food_reference archive.zip`. The importer checks the pinned digest, filters names, joins IDs and records nutrients and components. Rebuilding returned zero changes, zero quarantined records and no missing tracked nutrients. GET /api/v1/reference?q=firni reads the local extract. This sample is selective and cannot represent regional Indian food comprehensively.

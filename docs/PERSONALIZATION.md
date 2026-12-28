# Preference ranking

Diet, ingredients, preparation and price limits filter candidates before scoring. Ranking combines available taste, intent, history, price and novelty signals. A stored slider default alone carries no evidence of a taste preference. Explicit settings take precedence over inferred ratings and bounded feedback adjustments. Opposing spice adjustments produce a mixed signal. Scores order candidates and do not measure a probability of enjoyment.

The feedback model reads only the caller’s history. New learning events capture the dish attributes, cuisine and ingredients available when the event occurred. Runtime passes the complete catalog for older events without snapshots, separately from the eligible shortlist. The [recorded simulations](evaluation/personalization.json) and [learning experiment](learning/README.md) remain historical results on synthetic data.

## Upgrading an existing database

Back up the database before upgrading. Run `python -m alembic -c tasteai/alembic.ini upgrade head` before starting the new application. Revision `b347e0d25f71` follows `4cee407da920`. It adds a learning switch and baseline to taste profiles, plus feedback context and an optional key unique per account. Existing rows remain accessible.

New feedback can be corrected or deleted. Replay starts from the stored baseline and respects explicit settings. Removing a rating can expose an earlier rating of the same dish. Older profiles lack a reliable mapping from individual events to materialized levels, cuisines and likes. The first replay preserves those values and marks prior inferred levels as legacy. Removing an old event removes its direct history signal but cannot reconstruct the original baseline. A preference reset clears those inherited values.

To return to the previous schema from this revision, stop the application and run `python -m alembic -c tasteai/alembic.ini downgrade 4cee407da920`. This drops the new columns and index, including pause flags, snapshots and retry keys. Restore the backup for exact pre-upgrade state.

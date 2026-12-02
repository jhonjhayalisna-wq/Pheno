CURRENT BATCH > VIEW SENSOR > SPECTRAL RESPONSE:

if the "QUALITY" scanned by the NIR is not GOOD,,do not scan for MOISTURE CONTENT,do not display on the database,it should not have moisture content if the QUALITY scanned by the NIR is not GOOD, mositure is only for GOOD BEANS,so there should only be moisture displayed if the bean is good,

make sure no other fucntionalities was changed

Result:

Implemented the moisture gate: the NIR moisture predictor now runs only when NIR quality is GOOD. Non-GOOD or unavailable results stay blank in the sensor and current-batch views, and non-GOOD samples cannot retain moisture in the database. Existing GOOD-bean moisture behavior is preserved. See dashboard.py, current_batch.py, and repository.py.

Validation: 29 tests and 7 subtests passed; syntax and diff checks passed. One unrelated test, test_total_batch_price_uses_grade_scores_effects_and_batch_weight, failed because its fixture does not initialize the dashboard’s bean counters.

CURRENT BATCH > BEAN DATA SHEET:

- are the BEAN ID in ALL BEANS and MOSITURE the same, are they in the same column in the DATABASE?

Make sure no fucntionalities was changed
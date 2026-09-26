# Task4 controller engineering decision

Ruling: use an isolated compilation view to synchronize historical subworkflow output FieldDefs from actual selected pins, while retaining the exact selected immutable definition for audit snapshots — Task3 selected-output validation must match the runtime central output gate without rewriting history or expanding public interfaces — cost if wrong: extra copying/cache validity complexity; require fact immutability and cache-selection regressions, preserve raw selected-version audit provenance.

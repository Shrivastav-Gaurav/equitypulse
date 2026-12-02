get_financials fixtures follow the layout recorded in the T22 live checks on 2026-12-02 (5 calls):
`data` = {symbol, section, statement, period_type, `periods` (oldest first), parallel `basis`,
`available_from`, `available_from_estimated` lists, `metrics` {name: {unit, values}}, eps_basis};
`meta` = {count, from, to, `next_to` (no has_more), oldest_period_held, note, data_as_of}.
Values are synthetic: no Tapetide data is committed.

Pledge, shareholding and lender fixtures are still built from the tool schemas (not yet called
live; deferred until Growth, Quality and Valuation pass gate check 4).

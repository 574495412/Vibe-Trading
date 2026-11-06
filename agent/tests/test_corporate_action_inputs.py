from backtest.engines.corporate_action_inputs import resolve_vendor_split_events


def test_vendor_spinoff_factor_never_multiplies_parent_and_child():
    events = [{'symbol': 'GE.US', 'date': '2024-04-02', 'kind': 'split', 'ratio': 1.253},
              {'symbol': 'GE.US', 'date': '2024-04-02', 'kind': 'distribution', 'child': 'GEV.US', 'ratio': .25}]
    actions, audit = resolve_vendor_split_events(events)
    assert actions == events[1:]
    assert audit[0]['resolution'] == 'PRICE_ONLY_DISTRIBUTION_FACTOR_REMOVED'
    assert events[0]['kind'] == 'split'  # Original evidence retained.


def test_unknown_adjustment_and_real_fractional_split_are_distinct():
    events = [{'symbol': 'WRB.US', 'date': '2024-07-11', 'kind': 'split', 'ratio': 1.5}]
    actions, _ = resolve_vendor_split_events(events)
    assert actions[0]['kind'] == 'unsupported'
    actions, _ = resolve_vendor_split_events(events, {
        ('WRB.US', '2024-07-11'): {'kind': 'split', 'ratio': 1.5, 'source': 'issuer-confirmed-fixture'}})
    assert actions[0]['kind'] == 'split' and actions[0]['ratio'] == 1.5


def test_existing_integer_model_is_labeled_and_preserved():
    events = [{'symbol': 'A.US', 'date': '2024-01-02', 'kind': 'split', 'ratio': 4}]
    actions, _ = resolve_vendor_split_events(events)
    assert actions[0]['ratio'] == 4
    assert actions[0]['entitlement_basis'] == 'declared_integer_forward_split_research_model'

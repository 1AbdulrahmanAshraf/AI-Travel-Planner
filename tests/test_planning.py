from travel.schemas import Trip,Plan
from travel.planning import validate
from travel.demo import DEMO_TRIP
from travel.data import attractions,hotels
import pytest

def candidate(hotel="ah1"):
    return Plan.model_validate({"hotel_id":hotel,"days":[
        {"day":1,"visits":[{"attraction_id":"a1","start":"10:00"},{"attraction_id":"a4","start":"14:00"}]},
        {"day":2,"visits":[{"attraction_id":"a2","start":"10:00"},{"attraction_id":"a5","start":"14:00"}]},
        {"day":3,"visits":[{"attraction_id":"a7","start":"10:00"}]}],"source_ids":["example:1"]})

def test_budget_replan():
    expensive=validate(DEMO_TRIP,candidate("ah2"),{"example:1"})
    cheaper=validate(DEMO_TRIP,candidate(),{"example:1"})
    assert not expensive.valid and any("Budget exceeded" in x for x in expensive.issues)
    assert cheaper.valid, cheaper.issues
    assert cheaper.budget.total==sum([cheaper.budget.food,cheaper.budget.reserve,cheaper.budget.accommodation,cheaper.budget.transport,cheaper.budget.activities])
    assert cheaper.budget.remaining==DEMO_TRIP.budget-cheaper.budget.total

def test_sources_and_overlap():
    plan=candidate()
    plan.days[0].visits[1].start="10:30"
    result=validate(DEMO_TRIP,plan,set())
    assert not result.valid
    assert any("source IDs" in issue for issue in result.issues)
    assert any("overlap" in issue for issue in result.issues)

def test_group_room_cost():
    result=validate(DEMO_TRIP.model_copy(update={"travelers":3,"budget":15000}),candidate(),{"example:1"})
    assert result.budget.accommodation==2600

def test_empty_search():
    assert attractions("Cairo",max_ticket=-1)==[]
    assert hotels("Luxor",max_nightly=1)==[]

def test_bad_input():
    with pytest.raises(ValueError): Trip(destination="Cairo",budget=-1,days=2,travelers=1,interests=["history"])

def test_invalid_hotel():
    assert not validate(DEMO_TRIP,candidate("lh1"),{"example:1"}).valid

def test_partial_unavailable_interest_is_warning():
    trip=DEMO_TRIP.model_copy(update={"interests":["history","beaches","food","archaeology"]})
    result=validate(trip,candidate(),{"example:1"})
    assert result.valid
    assert any("archaeology" in warning for warning in result.warnings)

def test_minimum_required_budget():
    from travel.planning import minimum_required_budget

    trip = Trip(
        destination="Cairo",
        budget=500,
        days=3,
        travelers=1,
        interests=["history"]
    )

    minimum = minimum_required_budget(trip)

    assert minimum == 2200
    assert trip.budget < minimum
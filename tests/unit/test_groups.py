import pytest

from src.converter.logic import MAX_GROUPS, ConversionError, convert, convert_in_groups


def chirp(count):
    rows = [f"{i},CH{i},{146 + i / 1000:.6f}" for i in range(1, count + 1)]
    return "\n".join(["Location,Name,Frequency", *rows]) + "\n"


def names(output):
    return [line.split(",")[0] for line in output.splitlines()[1:]]


@pytest.mark.parametrize("count, sizes", [
    (1, [1]), (29, [29]), (30, [30]), (31, [30, 1]), (60, [30, 30]), (61, [30, 30, 1]),
])
def test_btech_output_is_split_into_groups_of_30(count, sizes):
    result = convert_in_groups(chirp(count), "chirp", "btech")
    assert [len(names(group.output)) for group in result.groups] == sizes
    # Every channel is there once, in order
    assert [name for group in result.groups for name in names(group.output)] == [f"CH{i}" for i in range(1, count + 1)]
    assert [n for group in result.groups for n in group.channel_numbers] == list(range(1, count + 1))
    assert result.warning is None


@pytest.mark.parametrize("output_format", ["chirp", "clipboard"])
def test_other_formats_are_not_split(output_format):
    content = chirp(61)
    [group] = convert_in_groups(content, "chirp", output_format).groups
    assert group.output == convert(content, "chirp", output_format).output


def test_groups_are_filled_with_the_selected_channels():
    selected = set(range(2, 62, 2)) | {61}
    result = convert_in_groups(chirp(61), "chirp", "btech", selected)
    assert [group.channel_numbers for group in result.groups] == [list(range(2, 62, 2)), [61]]
    assert names(result.groups[1].output) == ["CH61"]
    assert len(result.channels) == 61


def test_warnings_are_only_about_selected_channels():
    content = "Location,Name,Frequency,Mode\n1,EMPTY,,FM\n2,GOOD,146.52,FM\n3,,,FM\n"
    assert convert_in_groups(content, "chirp", "btech", {2}).warning is None
    # An unnamed channel is called by its number in the preview
    assert convert_in_groups(content, "chirp", "btech", {2, 3}).warning == "No receive frequency (channel 3)."


def test_a_warning_shared_by_groups_is_listed_once():
    content = chirp(31).replace(",CH1,", ",=A,").replace(",CH31,", ",=B,")
    assert convert_in_groups(content, "chirp", "btech").warning.count("apostrophe") == 1


@pytest.mark.parametrize("selected", [set(), {99}])
def test_nothing_selected(selected):
    result = convert_in_groups(chirp(2), "chirp", "btech", selected)
    assert result.groups == []
    assert "at least one" in result.warning
    assert len(result.channels) == 2


def test_number_of_groups_is_limited():
    limit = 30 * MAX_GROUPS
    content = chirp(limit + 1)
    result = convert_in_groups(content, "chirp", "btech")
    assert result.groups == []
    assert str(limit) in result.warning
    assert len(convert_in_groups(content, "chirp", "btech", set(range(1, limit + 1))).groups) == MAX_GROUPS


def test_unknown_formats_are_refused():
    for formats in (("auto", "btech"), ("other", "btech"), ("chirp", "other")):
        with pytest.raises(ConversionError):
            convert_in_groups("a,b\n1,2\n" if formats[0] == "auto" else chirp(1), *formats)

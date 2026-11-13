"""The printed delivery note.

The real template is the client's file and isn't in the repository, so these
tests print on a stand-in page of the same size. They read the text back out
of the PDF with pdfplumber and check that each value landed inside its box.
How it looks is checked by eye against the real template.
"""

import io
from decimal import Decimal

import pdfplumber
import pytest
from weasyprint import HTML

from app.config import settings
from app.pdf.delivery_note import (
    CLIENT_BOX,
    DATE_BOX,
    ITEM_COLUMN,
    LOCATION_BOX,
    MAX_SIZE,
    NUMBER_BOX,
    PADDING,
    PO_BOX,
    QTY_COLUMN,
    SR_NO_COLUMN,
    UNIT_COLUMN,
    Box,
    direction,
    fit_size,
    format_quantity,
    row_box,
    text_width,
)
from tests.test_delivery_note_cancel import cancel, receive

STAND_IN_TEXT = "STAND-IN TEMPLATE"


def blank_page(width: str, height: str) -> bytes:
    return HTML(
        string=f"<style>@page {{ size: {width} {height}; margin: 20pt }}</style>"
        f"<p>{STAND_IN_TEXT}</p>"
    ).write_pdf()


@pytest.fixture(autouse=True)
def template(tmp_path, monkeypatch):
    """A Letter page with one line of text, standing in for the client's template."""
    path = tmp_path / "template.pdf"
    path.write_bytes(blank_page("612pt", "792pt"))
    monkeypatch.setattr(settings, "delivery_note_template", path)
    return path


# --- Helpers ---


@pytest.fixture
def customer(client):
    return client.post(
        "/customers", json={"name": "Al Noor Trading", "address": "Industrial Area 2, Dammam"}
    ).json()


@pytest.fixture
def make_items(create_item):
    def make(*names):
        """names: (name_ar, name_en) pairs; item codes are 1, 2, 3, ..."""
        return [
            create_item(code=code, name_ar=ar, name_en=en)
            for code, (ar, en) in enumerate(names, start=1)
        ]

    return make


def confirmed(client, customer, lines, **fields):
    """Create and confirm a note. lines: [(item, quantity, unit_price)]."""
    for item, quantity, _ in lines:
        receive(client, item, quantity, "10")
    body = {
        "customer_id": customer["id"],
        "po_number": "PO-1",
        "lines": [
            {"item_id": item["id"], "quantity": quantity, "unit_price": price}
            for item, quantity, price in lines
        ],
    } | fields
    draft = client.post("/delivery-notes", json=body)
    assert draft.status_code == 201, draft.text
    response = client.post(f"/delivery-notes/{draft.json()['id']}/confirm")
    assert response.status_code == 200, response.text
    return response.json()


def get_pdf(client, note):
    return client.get(f"/delivery-notes/{note['id']}/pdf")


def printed(client, note):
    """The first page of the note's PDF."""
    response = get_pdf(client, note)
    assert response.status_code == 200, response.text
    return pdfplumber.open(io.BytesIO(response.content)).pages[0]


def chars_in(page, box: Box):
    """The letters the app printed (in its own fonts) inside the box.

    Wholly inside from left to right; from top to bottom, by their middle,
    as pdfplumber makes Arabic letters' boxes taller than the letters are.
    """
    return [
        char
        for char in page.chars
        if "Print-" in char["fontname"]
        and box.left <= char["x0"]
        and char["x1"] <= box.right
        and box.top <= (char["top"] + char["bottom"]) / 2 <= box.bottom
    ]


def text_in(page, box: Box) -> str:
    """The text inside the box except Arabic letters, left to right, top to
    bottom, without spaces. (For Arabic, see arabic_in.)"""
    chars = [char for char in chars_in(page, box) if direction(char["text"]) != "rtl"]
    chars.sort(key=lambda char: (round(char["top"]), char["x0"]))
    return "".join(char["text"] for char in chars).replace(" ", "")


def arabic_in(page, box: Box) -> list[str]:
    """The Arabic letters inside the box, in no particular order."""
    letters = "".join(char["text"] for char in chars_in(page, box))
    return sorted(letter for letter in letters if direction(letter) == "rtl")


def letters_of(text: str) -> list[str]:
    return sorted(text.replace(" ", ""))


def no_spaces(text: str) -> str:
    return text.replace(" ", "")


def all_text(page) -> str:
    return no_spaces("".join(char["text"] for char in page.chars))


# --- What's printed where ---


def test_prints_the_details_in_their_boxes(client, customer, make_items):
    [cumin] = make_items(("كمون", "Cumin"))
    note = confirmed(
        client,
        customer,
        [(cumin, "30", "14")],
        po_number="PO-2026-0457",
        delivery_date="2026-01-05",
        delivery_location="Dammam warehouse,\ngate 3",
    )

    page = printed(client, note)

    assert text_in(page, DATE_BOX) == "05/01/2026"
    assert text_in(page, NUMBER_BOX) == str(note["number"])
    assert text_in(page, PO_BOX) == "PO-2026-0457"
    assert text_in(page, CLIENT_BOX) == "AlNoorTrading"
    assert text_in(page, LOCATION_BOX) == "Dammamwarehouse,gate3"  # one line


def test_prints_each_line_in_its_row(client, customer, make_items):
    beans, chickpeas, lentils = make_items(
        ("فول", "Fava beans"), ("حمص", "Chickpeas"), ("عدس", "Lentils")
    )
    note = confirmed(
        client,
        customer,
        [(lentils, "12.5", "9"), (beans, "1500", "6"), (chickpeas, "30", "7")],
    )

    page = printed(client, note)

    rows = [
        (
            text_in(page, row_box(row, SR_NO_COLUMN)),
            text_in(page, row_box(row, QTY_COLUMN)),
            text_in(page, row_box(row, UNIT_COLUMN)),
        )
        for row in range(3)
    ]
    # In the note's order; Sr. No is the item's code.
    assert rows == [("3", "12.5", "KG"), ("1", "1,500", "KG"), ("2", "30", "KG")]
    assert "Lentils" in text_in(page, row_box(0, ITEM_COLUMN))
    assert arabic_in(page, row_box(0, ITEM_COLUMN)) == letters_of("عدس")
    for row in range(3, 8):
        assert chars_in(page, row_box(row, ITEM_COLUMN)) == []  # the rest stay empty


def test_arabic_is_printed_right_to_left(client, customer, make_items):
    [cumin] = make_items(("كمون", "Cumin"))
    note = confirmed(
        client, customer, [(cumin, "5", "14")], delivery_location="المنطقة الصناعية الثانية"
    )

    page = printed(client, note)

    letters = sorted(chars_in(page, row_box(0, ITEM_COLUMN)), key=lambda char: char["x0"])
    arabic = [char["text"] for char in letters if direction(char["text"]) == "rtl"]
    assert arabic[-1] == "ك"  # the first letter is the rightmost
    assert arabic[0] == "ن"
    assert arabic_in(page, LOCATION_BOX) == letters_of("المنطقة الصناعية الثانية")


def test_eight_lines_fit(client, customer, make_items):
    items = make_items(*[("صنف", f"Item {n}") for n in range(1, 9)])
    note = confirmed(client, customer, [(item, "1", "5") for item in items])

    page = printed(client, note)

    assert [text_in(page, row_box(row, SR_NO_COLUMN)) for row in range(8)] == [
        str(n) for n in range(1, 9)
    ]
    assert [text_in(page, row_box(row, ITEM_COLUMN)) for row in range(8)] == [
        f"Item{n}" for n in range(1, 9)
    ]


def test_long_names_are_printed_smaller_and_stay_in_their_cell(client, customer, make_items):
    long_en = "Green freekeh roasted over a wood fire, special Ramadan packing, 25 kg bags"
    long_ar = "فريكة خضراء محمصة على الحطب، تعبئة خاصة لموسم رمضان"
    [freekeh] = make_items((long_ar, long_en))
    note = confirmed(client, customer, [(freekeh, "5", "14")])

    page = printed(client, note)

    cell = row_box(0, ITEM_COLUMN)
    assert text_in(page, cell).endswith(no_spaces(long_en))  # all of it, inside the cell
    assert arabic_in(page, cell) == sorted(
        letter for letter in long_ar if direction(letter) == "rtl"
    )
    assert max(char["size"] for char in chars_in(page, cell)) < MAX_SIZE


def test_no_prices_are_printed(client, customer, make_items):
    [cumin] = make_items(("كمون", "Cumin"))
    note = confirmed(client, customer, [(cumin, "30", "987.65")])  # total 29,629.50

    text = all_text(printed(client, note))

    assert "987" not in text
    assert "29629" not in text.replace(",", "")


def test_the_name_printed_is_the_one_from_when_it_was_confirmed(client, customer, make_items):
    [cumin] = make_items(("كمون", "Cumin"))
    note = confirmed(client, customer, [(cumin, "5", "14")])
    client.patch(f"/customers/{customer['id']}", json={"name": "Al Noor Group"})

    page = printed(client, note)

    assert text_in(page, CLIENT_BOX) == "AlNoorTrading"  # as on the paper copy


def test_the_template_page_is_kept(client, customer, make_items):
    [cumin] = make_items(("كمون", "Cumin"))
    note = confirmed(client, customer, [(cumin, "5", "14")])

    response = get_pdf(client, note)
    pdf = pdfplumber.open(io.BytesIO(response.content))

    assert len(pdf.pages) == 1
    assert (pdf.pages[0].width, pdf.pages[0].height) == (612, 792)
    assert no_spaces(STAND_IN_TEXT) in all_text(pdf.pages[0])
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == (
        f'inline; filename="delivery-note-{note["number"]}.pdf"'
    )


# --- Cancelled notes and drafts ---


def test_a_cancelled_note_is_stamped(client, customer, make_items):
    [cumin] = make_items(("كمون", "Cumin"))
    note = confirmed(client, customer, [(cumin, "5", "14")])
    assert "CANCELLED" not in all_text(printed(client, note))

    cancel(client, note)

    page = printed(client, note)
    assert "CANCELLED" in all_text(page)
    assert text_in(page, NUMBER_BOX) == str(note["number"])  # still the same note


def test_a_draft_cannot_be_printed(client, customer, make_items):
    [cumin] = make_items(("كمون", "Cumin"))
    draft = client.post(
        "/delivery-notes",
        json={
            "customer_id": customer["id"],
            "po_number": "PO-1",
            "lines": [{"item_id": cumin["id"], "quantity": "5", "unit_price": "14"}],
        },
    ).json()

    response = get_pdf(client, draft)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "delivery_note_not_confirmed"


def test_a_missing_note(client):
    assert client.get("/delivery-notes/999999/pdf").status_code == 404


# --- When the template isn't right ---


def test_a_missing_template_is_reported(client, customer, make_items, tmp_path, monkeypatch):
    [cumin] = make_items(("كمون", "Cumin"))
    note = confirmed(client, customer, [(cumin, "5", "14")])
    monkeypatch.setattr(settings, "delivery_note_template", tmp_path / "nowhere.pdf")

    response = get_pdf(client, note)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "pdf_template_unavailable"
    assert "nowhere" not in response.text  # server paths stay in the server's log


def test_a_template_of_another_size_is_refused(client, customer, make_items, template):
    """The boxes were measured on a Letter page; on A4 they'd be in the wrong places."""
    [cumin] = make_items(("كمون", "Cumin"))
    note = confirmed(client, customer, [(cumin, "5", "14")])
    template.write_bytes(blank_page("A4", ""))

    response = get_pdf(client, note)

    assert response.status_code == 503


# --- The pieces ---


@pytest.mark.parametrize(
    "quantity, text",
    [
        ("30.000", "30"),
        ("12.500", "12.5"),
        ("1500.000", "1,500"),
        ("10.000", "10"),
        ("0.250", "0.25"),
    ],
)
def test_format_quantity(quantity, text):
    assert format_quantity(Decimal(quantity)) == text


@pytest.mark.parametrize(
    "text, expected",
    [("Al Noor", "ltr"), ("مؤسسة النور", "rtl"), ("2 مؤسسة النور", "rtl"), ("PO-2 فرع", "ltr")],
)
def test_direction_follows_the_first_letter(text, expected):
    assert direction(text) == expected


def test_longer_text_gets_a_smaller_size_that_fits():
    box = row_box(0, QTY_COLUMN)
    sizes = [fit_size(text, box) for text in ("1", "1,500", "1,500,000.5")]

    assert sizes[0] == MAX_SIZE
    assert sizes[0] >= sizes[1] > sizes[2]
    for text, size in zip(("1", "1,500", "1,500,000.5"), sizes, strict=True):
        assert text_width(text, size) <= box.width - 2 * PADDING

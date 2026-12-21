def test_fixtures_work(invoices_dir, labels, fake_client_for):
    assert len(list(invoices_dir.glob("*.pdf"))) == 6
    assert "rechnung_002_C.pdf" in labels
    
    client = fake_client_for("rechnung_002_C.pdf", extra_answers=["kaputt"])
    first = client.chat.completions.create(model="x", temperature=0)
    second = client.chat.completions.create(model="x")
    
    assert first.choices[0].message.content == "kaputt"
    assert "invoice_number" in second.choices[0].message.content
    assert client.calls[0]["temperature"] == 0
    print(invoices_dir)
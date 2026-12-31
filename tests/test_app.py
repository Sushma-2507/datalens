from datalens import create_app


def test_placeholder_page_still_renders():
    app = create_app()
    app.config.update(TESTING=True)

    response = app.test_client().get("/")

    assert response.status_code == 200
    assert "DataLens" in response.get_data(as_text=True)
    assert "Project foundation is running" in response.get_data(as_text=True)

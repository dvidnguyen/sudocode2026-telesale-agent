"""Run upstream in its own module so Pydantic can resolve its request types."""
if __name__ == "__main__":
    from apps.openai_speech import main

    main()

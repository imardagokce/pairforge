"""Turkish messages for aider/io.py and aider/i18n.py."""

MESSAGES = {
    "Please answer with one of: {answers}": "Lütfen şunlardan biriyle cevap verin: {answers}",
    "Start it with: ollama serve": "Şununla başlatın: ollama serve",
    "Start the local server in LM Studio.": "LM Studio içinde yerel sunucuyu başlatın.",
    "Start it with: llama-server -m <model.gguf>": "Şununla başlatın: llama-server -m <model.gguf>",
    "Could not reach {name} at {base_url}. {hint}\nThen try again, or use /local to list the running servers.": (  # noqa: E501
        "{name} sunucusuna {base_url} adresinden ulaşılamadı. {hint}\nSonra tekrar deneyin ya da"
        " çalışan sunucuları /local ile listeleyin."
    ),
}

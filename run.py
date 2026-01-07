from dotenv import load_dotenv
from app import create_app

# Lädt Umgebungsvariablen aus .env
load_dotenv()

app = create_app()

if __name__ == '__main__':
    # Startet den Server auf Port 9090
    # Host 0.0.0.0 macht ihn auch von außen/Docker erreichbar
    app.run(host='0.0.0.0', port=9099, debug=True)
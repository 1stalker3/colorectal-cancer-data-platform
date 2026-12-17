import os

import psycopg
from dotenv import load_dotenv

load_dotenv()

connection = psycopg.connect(
    host="127.0.0.1",
    port=os.getenv("POSTGRES_PORT", "5432"),
    dbname=os.getenv("POSTGRES_DB"),
    user=os.getenv("POSTGRES_USER"),
    password=os.getenv("POSTGRES_PASSWORD"),
    connect_timeout=5,
)

try:
    with connection.cursor() as cursor:
        cursor.execute("SELECT version();")
        version = cursor.fetchone()[0]

        cursor.execute(
            """
            SELECT schema_name
            FROM information_schema.schemata
            WHERE schema_name = 'research';
            """
        )
        schema = cursor.fetchone()

    print("PostgreSQL connection: OK")
    print("Database:", os.getenv("POSTGRES_DB"))
    print("Schema:", schema[0] if schema else "NOT FOUND")
    print("Server:", version.split(",")[0])

finally:
    connection.close()

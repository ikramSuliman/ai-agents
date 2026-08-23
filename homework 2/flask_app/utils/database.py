"""
database.py — manages all interactions with the SQLite database.

A database is an organized way to store and retrieve data. We use SQLite,
which stores everything in a single file (resume.db) — no server needed.
 
This file is organized as a class called `database`. You learned about classes
in your OOP course: a class bundles related data and functions together.
Here, the class bundles all database operations (creating tables, inserting
data, querying data) into one place.

HOW THE DATA IS ORGANIZED:
  institutions  (e.g. Michigan State University)
      └── positions  (e.g. Instructor)
              └── experiences  (e.g. CSE 491)
                      └── skills  (e.g. Python, level 10)
"""
import sqlite3
import csv
import os
import json
import math
from io import StringIO

from flask_app.utils.embeddings import generate_embedding


# Path to the SQLite database file — created automatically on first run
DB_PATH = 'flask_app/database/resume.db'


# Tables must be created in this order because of foreign key relationships.
TABLE_ORDER = [
    'institutions',
    'positions',
    'experiences',
    'skills',
    'llm_roles'
]
# Which columns get combined into the text that gets embedded for each
# table, and each table's primary key column.
EMBEDDING_FIELDS = {
    'institutions': ['name', 'department'],
    'positions':    ['title', 'responsibilities'],
    'experiences':  ['name', 'description'],
    'skills':       ['name'],
}

ID_COLUMNS = {
    'institutions': 'inst_id',
    'positions':    'position_id',
    'experiences':  'experience_id',
    'skills':       'skill_id',
}

class database:
    """
    Manages all interactions with the SQLite resume database.

    Usage:
        db = database()
        db.createTables(purge=True)
        data = db.getResumeData()
    """

    def __init__(self):
        """
        Store the path to the database file.
        """
        self.db_path = DB_PATH

    # ------------------------------------------------------------------
    # CORE QUERY FUNCTION
    # ------------------------------------------------------------------

    def query(self, sql, params=()):
        """
        Execute any SQL statement and return results as a list of dicts.

        Args:
            sql    (str):   The SQL statement to run.
            params (tuple): Values to safely substitute into the SQL.

        Returns:
            list: A list of dicts for SELECT queries; empty list otherwise.
        """

        # Connect to the database file.
        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.row_factory = sqlite3.Row
            cursor = connection.cursor()
            cursor.execute(sql, params)
            results = []
            if sql.strip().upper().startswith(('SELECT', 'PRAGMA')):
               results = [dict(row) for row in cursor.fetchall()]
            connection.commit()
        finally:
            connection.close()
        return results

    # ------------------------------------------------------------------
    # TABLE SETUP
    # ------------------------------------------------------------------

    def createTables(self, purge=False):
        """
        Create all database tables and load initial data from CSV files.

        Args:
            purge (bool): If True, drop existing tables first.
        """
        data_folder = 'flask_app/database/'

        if purge:
            # Drop tables in reverse order.
            for table in reversed(TABLE_ORDER):
                self.query(f"DROP TABLE IF EXISTS {table}")

        # Create and seed every table.
        for table in TABLE_ORDER:
            self._create_table(data_folder, table)
            self._seed_table(data_folder, table)

    def _create_table(self, data_folder, table):
        """
        Read the SQL file for a table and execute it.
        """
        sql_file = os.path.join(
            data_folder,
            'create_tables',
            f'{table}.sql'
        )

        with open(sql_file) as f:
            self.query(f.read())

    def _seed_table(self, data_folder, table):
        """
        Load initial data from a CSV file into a table.
        """
        csv_file = os.path.join(
            data_folder,
            'initial_data',
            f'{table}.csv'
        )

        if not os.path.exists(csv_file):
            return

        with open(csv_file) as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        if not rows:
            return

        columns = list(rows[0].keys())
        placeholders = ', '.join(['?' for _ in columns])
        column_names = ', '.join(columns)

        sql = (
            f"INSERT OR IGNORE INTO {table} "
            f"({column_names}) VALUES ({placeholders})"
        )

        # Convert "NULL" strings from CSV into Python None.
        values = [
            tuple(
                None if cell == 'NULL' else cell
                for cell in row.values()
            )
            for row in rows
        ]

        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row

        cursor = connection.cursor()
        cursor.executemany(sql, values)

        connection.commit()
        connection.close()

        print(f"  Loaded data for table: {table}")

    # ------------------------------------------------------------------
    # LLM ROLE DATA
    # ------------------------------------------------------------------

    def getLLMRoles(self):
        """
        Return all LLM role configurations as a dictionary.

        Example:
            {
                "Database Read Expert": {
                    "role": "Database Read Expert",
                    "domain": "...",
                    ...
                }
            }
        """
        rows = self.query("SELECT * FROM llm_roles")

        return {
            row['role']: row
            for row in rows
        }

    def insertRows(self, table, columns, values):
        value_sql, bound_params = [], []

        for value in values:
            if isinstance(value, str) and value.strip().startswith("(SELECT"):
                value_sql.append(value)
            else:
                value_sql.append("?")
                bound_params.append(value)

        sql = (
            f"INSERT INTO {table} "
            f"({', '.join(columns)}) "
            f"VALUES ({', '.join(value_sql)})"
        )

        connection = sqlite3.connect(self.db_path)

        try:
            connection.execute("PRAGMA foreign_keys = ON")
            cursor = connection.cursor()
            cursor.execute(sql, tuple(bound_params))

            new_row_id = cursor.lastrowid

            connection.commit()

        finally:
            connection.close()

        if table in EMBEDDING_FIELDS:
            self._updateEmbedding(table, new_row_id)

    def _updateEmbedding(self, table, row_id):
        
        id_column = ID_COLUMNS[table]

        rows = self.query(
            f"SELECT * FROM {table} WHERE {id_column} = ?",
            (row_id,)
        )

        if not rows:
            return

        row = rows[0]

        text = " ".join(
            str(row[field])
            for field in EMBEDDING_FIELDS[table]
            if row.get(field)
        )

        embedding = generate_embedding(text)

        connection = sqlite3.connect(self.db_path)

        try:
            connection.execute(
                f"UPDATE {table} SET embedding = ? WHERE {id_column} = ?",
                (json.dumps(embedding), row_id),
            )

            connection.commit()

        finally:
            connection.close()


    def backfillEmbeddings(self):
        """
        Generate embeddings for any row that doesn't have one yet.

        CSV-seeded rows do not go through insertRows(), so this method
        generates embeddings for those rows.
        """
        for table in EMBEDDING_FIELDS:
            id_column = ID_COLUMNS[table]

            rows = self.query(
                f"SELECT {id_column} FROM {table} WHERE embedding IS NULL"
            )

            for row in rows:
                self._updateEmbedding(
                    table,
                    row[id_column]
                )

            if rows:
                print(
                    f"  Generated embeddings for "
                    f"{len(rows)} {table} row(s)"
                )

    def semanticSearch(self, query_text, table, top_k=5):
        """
        Find the most relevant rows using embedding cosine similarity.
        """

        if table not in EMBEDDING_FIELDS:
            return []

        query_embedding = generate_embedding(query_text)

        rows = self.query(
            f"SELECT * FROM {table} WHERE embedding IS NOT NULL"
        )

        results = []

        for row in rows:
            try:
                row_embedding = json.loads(row["embedding"])
            except (TypeError, json.JSONDecodeError):
                continue

            if not row_embedding:
                continue

            dot_product = sum(
                a * b
                for a, b in zip(query_embedding, row_embedding)
            )

            query_norm = math.sqrt(
                sum(a * a for a in query_embedding)
            )

            row_norm = math.sqrt(
                sum(b * b for b in row_embedding)
            )

            if query_norm == 0 or row_norm == 0:
                similarity = 0
            else:
                similarity = dot_product / (query_norm * row_norm)

            result = dict(row)
            result["similarity"] = similarity
            results.append(result)

        results.sort(
            key=lambda x: x["similarity"],
            reverse=True
        )

        return results[:top_k]
    # ------------------------------------------------------------------
    # RESUME DATA
    # ------------------------------------------------------------------

    def getResumeData(self):
        """
        Return the full resume as a nested dictionary.
        """
        resume = {}

        for institution in self.query("SELECT * FROM institutions"):
            inst_id = institution['inst_id']

            resume[inst_id] = dict(institution)
            resume[inst_id]['positions'] = {}

            positions = self.query(
                """
                SELECT *
                FROM positions
                WHERE inst_id = ?
                ORDER BY start_date DESC
                """,
                (inst_id,)
            )

            for position in positions:
                pos_id = position['position_id']

                resume[inst_id]['positions'][pos_id] = dict(position)
                resume[inst_id]['positions'][pos_id]['experiences'] = {}

                experiences = self.query(
                    """
                    SELECT *
                    FROM experiences
                    WHERE position_id = ?
                    ORDER BY start_date DESC
                    """,
                    (pos_id,)
                )

                for experience in experiences:
                    exp_id = experience['experience_id']

                    resume[inst_id]['positions'][pos_id][
                        'experiences'
                    ][exp_id] = dict(experience)

                    resume[inst_id]['positions'][pos_id][
                        'experiences'
                    ][exp_id]['skills'] = {}

                    skills = self.query(
                        """
                        SELECT *
                        FROM skills
                        WHERE experience_id = ?
                        """,
                        (exp_id,)
                    )

                    for skill in skills:
                        skill_id = skill['skill_id']

                        resume[inst_id]['positions'][pos_id][
                            'experiences'
                        ][exp_id]['skills'][skill_id] = dict(skill)

        self._format_dates(resume)

        return resume

    def _format_dates(self, resume):
        """
        Convert date strings to YYYY-MM format.
        """
        for institution in resume.values():
            for position in institution['positions'].values():
                position['start_date'] = self._short_date(
                    position['start_date']
                )

                position['end_date'] = (
                    self._short_date(position['end_date'])
                    or 'Present'
                )

                for experience in position['experiences'].values():
                    experience['start_date'] = self._short_date(
                        experience['start_date']
                    )

                    experience['end_date'] = (
                        self._short_date(experience['end_date'])
                        or ''
                    )

    def _short_date(self, date_string):
        """
        Return the YYYY-MM portion of a date string.
        """
        if date_string:
            return str(date_string)[:7]

        return None

    def getResumeText(self):
        """
        Return the resume as plain text for use as AI context.
        """
        resume = self.getResumeData()
        lines = []

        for institution in resume.values():
            lines.append(
                f"\nInstitution: {institution['name']} "
                f"({institution['type']}) — "
                f"{institution.get('city', '')}, "
                f"{institution.get('state', '')}"
            )

            for position in institution['positions'].values():
                lines.append(
                    f"  Position: {position['title']} "
                    f"({position['start_date']} "
                    f"to {position['end_date']})"
                )

                lines.append(
                    "  Responsibilities: "
                    f"{position.get('responsibilities', '')}"
                )

                for experience in position['experiences'].values():
                    lines.append(
                        f"    Experience: {experience['name']} — "
                        f"{experience.get('description', '')}"
                    )

                    for skill in experience['skills'].values():
                        lines.append(
                            f"      Skill: {skill['name']} "
                            f"(level {skill['skill_level']}/10)"
                        )

        return '\n'.join(lines)

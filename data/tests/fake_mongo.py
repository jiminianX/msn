"""
An in-memory stand-in for MongoDB, for tests.

install_store() makes db_connect talk to it instead of a real server,
so tests can run the real read and write code with no mongod. Shared
by the data and server tests.
"""
import data.db_connect as dbc


class PingableAdmin:
    def command(self, name, **kwargs):
        return {'ok': 1}


class StoredCollection:
    def __init__(self, docs):
        self._docs = docs

    def find(self, filt=None):
        # Fresh copies on purpose. db_connect.read() deletes _id from
        # each document it is handed, so returning the stored dicts
        # would make a second read raise KeyError. Real pymongo decodes
        # new dicts per call, so copying is the faithful behaviour.
        docs = [dict(doc) for doc in self._docs]
        if filt:
            docs = [doc for doc in docs
                    if all(doc.get(k) == v for k, v in filt.items())]
        return docs

    def insert_one(self, doc):
        stored = dict(doc)
        stored[dbc.MONGO_ID] = len(self._docs) + 1
        self._docs.append(stored)
        # Real pymongo mutates the dict it is given by setting _id on
        # it. Mimicking that is what makes the "no _id in the returned
        # record" test meaningful rather than vacuous.
        doc[dbc.MONGO_ID] = stored[dbc.MONGO_ID]
        return stored

    def update_one(self, filt, update, upsert=False):
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in filt.items()):
                doc.update(update['$set'])
                return StoredUpdateResult(1)
        return StoredUpdateResult(0)

    def delete_one(self, filt):
        for index, doc in enumerate(self._docs):
            if all(doc.get(k) == v for k, v in filt.items()):
                del self._docs[index]
                return StoredDeleteResult(1)
        return StoredDeleteResult(0)


class StoredDeleteResult:
    def __init__(self, deleted_count):
        self.deleted_count = deleted_count


class StoredUpdateResult:
    def __init__(self, modified_count):
        self.modified_count = modified_count
        self.matched_count = modified_count


class StoredDB:
    def __init__(self, by_collection):
        self._by_collection = by_collection

    def __getitem__(self, collection):
        # setdefault, not a bare get: an insert into a collection the
        # store was not seeded with has to persist, the way it would
        # in a real database.
        return StoredCollection(
            self._by_collection.setdefault(collection, []))


class StoredClient:
    def __init__(self, by_collection):
        self._by_collection = by_collection
        self.admin = PingableAdmin()

    def __getitem__(self, db):
        return StoredDB(self._by_collection)

    def documents(self, collection):
        """Copies of what `collection` holds, to look at in a test."""
        return [dict(doc) for doc in self._by_collection.get(collection, [])]

    def replace_documents(self, collection, docs):
        """Make `collection` hold exactly `docs`, to set up a test."""
        self._by_collection[collection] = [dict(doc) for doc in docs]


def as_documents(records):
    """
    Give each record an _id, the way a seeded collection would have.
    """
    return [dict(record, **{dbc.MONGO_ID: number})
            for number, record in enumerate(records, start=1)]


def install_store(monkeypatch, by_collection):
    client = StoredClient(by_collection)
    monkeypatch.delenv('CLOUD_MONGO', raising=False)
    monkeypatch.setattr(dbc, 'client', None)
    monkeypatch.setattr(dbc.pm, 'MongoClient', lambda *a, **kw: client)
    return client

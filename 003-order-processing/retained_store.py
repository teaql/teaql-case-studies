"""Observe the real published memory store without replacing ID collection/SQL."""
import hashlib
from teaql.runtime.context import InMemoryIdSetStore


class ObservedIds:
    def __init__(self):
        self.delegate=InMemoryIdSetStore(max_entries=16,max_bytes=1048576)
        self.events=[]
        self.last_key=None

    @staticmethod
    def digest(key):return hashlib.sha256(key.encode()).hexdigest()

    def get(self,key):
        value=self.delegate.get(key);self.last_key=key
        self.events.append({'operation':'get','keySha256':self.digest(key),'hit':value is not None})
        return value

    def put(self,retained):
        self.delegate.put(retained)
        self.events.append({'operation':'put','keySha256':self.digest(retained.query_key),
            'idCount':len(retained.ids),'expiresAt':retained.expires_at})

    def invalidate(self,key):
        self.delegate.invalidate(key)
        self.events.append({'operation':'invalidate','keySha256':self.digest(key)})

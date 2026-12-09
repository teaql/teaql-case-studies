"""Owned test adapter over the exact published DataService transaction protocol.

Only the commit acknowledgement is injected; real SQLite queries/mutations and
commit/rollback run through the original provider. Not a production adapter.
"""


class InjectedCommitAcknowledgementLoss(ConnectionError):
    pass


class AcknowledgementFaultService:
    def __init__(self, provider, mode):
        if mode not in {'before', 'after'}:
            raise ValueError('Select an explicit test acknowledgement boundary')
        self.provider, self.mode = provider, mode
        self.events = []
        self.begins = 0

    def __getattr__(self, name):
        return getattr(self.provider, name)

    async def begin(self, context):
        self.begins += 1
        transaction = await self.provider.begin(context)
        self.events.append('real-sqlite-transaction-begun')
        return _AcknowledgementFaultTransaction(transaction, self)


class _AcknowledgementFaultTransaction:
    def __init__(self, transaction, owner):
        self.transaction, self.owner = transaction, owner

    def __getattr__(self, name):
        return getattr(self.transaction, name)

    async def commit(self, context):
        if self.owner.mode == 'after':
            await self.transaction.commit(context)
            self.owner.events.append('real-sqlite-commit-returned')
        self.owner.events.append('injected-commit-acknowledgement-loss-'+self.owner.mode)
        raise InjectedCommitAcknowledgementLoss('injected commit acknowledgement loss')

    async def rollback(self, context):
        await self.transaction.rollback(context)
        self.owner.events.append('real-provider-rollback-returned')

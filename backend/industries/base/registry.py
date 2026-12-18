"""Registry for business-specific modules over shared AI-BOS services."""


class IndustryRegistry:
    def __init__(self):
        self._modules = {}

    def register(self, module):
        key = module.config.key
        if key in self._modules:
            raise ValueError(f"Industry module already registered: {key}")
        self._modules[key] = module

    def get(self, key):
        return self._modules.get(key)

    def all(self):
        return tuple(self._modules[key] for key in sorted(self._modules))


industry_registry = IndustryRegistry()

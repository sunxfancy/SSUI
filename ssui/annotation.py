import functools
import inspect
from .config import SSUIConfig

callables = []
_SCALAR_TYPES = {t.__name__: t for t in (str, int, float, bool, bytes)}

# 用于记录 API 的装饰器
def workflow(func):
    signature = inspect.signature(func)
    # Resolve postponed names without evaluating expressions from sandboxed scripts.
    def resolve(annotation):
        if isinstance(annotation, str) and annotation.isidentifier():
            return func.__globals__.get(annotation, _SCALAR_TYPES.get(annotation, annotation))
        return annotation

    param_types = {
        param.name: resolve(param.annotation)
        for param in signature.parameters.values()
    }
    # 获取返回类型
    return_type = resolve(signature.return_annotation)

    # 将 API 添加到 callables 列表
    callables.append((func, param_types, return_type))

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        result = func(*args, **kwargs)
        return result
    return wrapper

def reset_callables():
    callables.clear()

def get_callables():
    return callables

def param(name, controller, default=None):
    def decorator(target):
        if inspect.isfunction(target):
            @functools.wraps(target)
            def wrapper(config: SSUIConfig, *args, **kwargs):
                if name not in config:
                    config.register(name, {
                        "controller": controller.__class__.__name__,
                        "args": controller,
                        "default": default
                    })
                result = target(config, *args, **kwargs)
                return result
            return wrapper
        elif inspect.isclass(target):
            original_init = target.__init__
            def new_init(self, config: SSUIConfig, *args, **kwargs):    
                if name not in config:
                    config.register(name, {
                        "controller": controller.__class__.__name__,
                        "args": controller,
                        "default": default
                    })
                original_init(self, config, *args, **kwargs)
            target.__init__ = new_init
            return target
        raise ValueError("Unsupported target type")

    return decorator

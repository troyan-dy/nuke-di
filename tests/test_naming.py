from nuke_di import Client
from nuke_di.naming import qualname, sname


class Outer:
    class Inner(Client): ...


def test_sname_names_a_class_a_function_and_an_instance() -> None:
    def handler() -> None: ...

    assert sname(Outer.Inner) == "Inner"
    assert sname(handler) == "handler"
    assert sname(Outer.Inner()) == "Inner"


def test_qualname_keeps_the_outer_class_and_drops_the_function() -> None:
    class Local(Client): ...

    assert qualname(Outer.Inner) == "Outer.Inner"
    assert qualname(Local) == "Local"

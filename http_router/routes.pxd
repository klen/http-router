# cython: language_level=3

from .router cimport Router


cdef class RouteMatch:

    cdef readonly bint path, method
    cdef readonly object target
    cdef readonly object params


cdef class Route:

    cdef readonly str path
    cdef readonly object methods
    cdef readonly object hosts
    cdef readonly object target
    cdef readonly bint has_methods
    cdef readonly bint has_hosts

    cpdef RouteMatch match(self, object path, object method, object host=*)


cdef class DynamicRoute(Route):

    cdef readonly object pattern
    cdef readonly dict params
    cdef readonly bint unquote
    cdef readonly object matcher
    cdef readonly object simple

    cpdef object _match_simple(self, str path)


cdef class PrefixedRoute(Route):

    pass


cdef class Mount(PrefixedRoute):

    pass

# cython: language_level=3

from .routes cimport DynamicRoute, Mount, Route, RouteMatch


cdef class Router:

    cdef readonly object plain
    cdef readonly list dynamic
    cdef readonly object dynamic_index

    cdef public bint trim_last_slash
    cdef public object validator
    cdef public object converter
    cdef readonly bint unquote_params

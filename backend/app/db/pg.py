"""Small PostgreSQL client over libpq (ctypes). Parameters are always sent separately ($1, $2...)."""
import ctypes
import ctypes.util
import json
from contextlib import contextmanager

_lib = ctypes.CDLL(ctypes.util.find_library("pq") or "libpq.so.5")


def _sig(name, restype, *argtypes):
    fn = getattr(_lib, name)
    fn.restype, fn.argtypes = restype, list(argtypes)
    return fn


P, S, I = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
connectdb = _sig("PQconnectdb", P, S)
status = _sig("PQstatus", I, P)
error_message = _sig("PQerrorMessage", S, P)
finish = _sig("PQfinish", None, P)
exec_params = _sig("PQexecParams", P, P, S, I, P, ctypes.POINTER(S), P, P, I)
exec_script = _sig("PQexec", P, P, S)
result_status = _sig("PQresultStatus", I, P)
error_field = _sig("PQresultErrorField", S, P, I)
result_error = _sig("PQresultErrorMessage", S, P)
ntuples = _sig("PQntuples", I, P)
nfields = _sig("PQnfields", I, P)
fname = _sig("PQfname", S, P, I)
ftype = _sig("PQftype", ctypes.c_uint, P, I)
getvalue = _sig("PQgetvalue", S, P, I, I)
getisnull = _sig("PQgetisnull", I, P, I, I)
clear = _sig("PQclear", None, P)

_CONVERT = {16: lambda v: v == "t", 20: int, 21: int, 23: int, 700: float, 701: float, 1700: float,
            114: json.loads, 3802: json.loads}


class DatabaseError(Exception):
    def __init__(self, message, code="", constraint=""):
        super().__init__(message)
        self.code, self.constraint = code, constraint


def _text(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return b"t" if value else b"f"
    if isinstance(value, (dict, list)):
        return json.dumps(value).encode()
    text = str(value)
    if "\x00" in text:
        raise DatabaseError("Text contains a NUL character", "22021")
    return text.encode()


class Connection:
    def __init__(self, url):
        self._conn = connectdb(url.encode())
        if status(self._conn) != 0:
            message = error_message(self._conn).decode(errors="replace")
            finish(self._conn)
            raise DatabaseError(message, "08000")

    def _rows(self, result):
        try:
            if result_status(result) not in (1, 2):  # command ok, tuples ok
                code = (error_field(result, ord("C")) or b"").decode()
                constraint = (error_field(result, ord("n")) or b"").decode()
                raise DatabaseError(result_error(result).decode(errors="replace"), code, constraint)
            names = [fname(result, i).decode() for i in range(nfields(result))]
            convert = [_CONVERT.get(ftype(result, i), str) for i in range(len(names))]
            return [{name: None if getisnull(result, r, c) else convert[c](getvalue(result, r, c).decode())
                     for c, name in enumerate(names)} for r in range(ntuples(result))]
        finally:
            clear(result)

    def query(self, sql, *params):
        values = (S * len(params))(*[_text(p) for p in params])
        return self._rows(exec_params(self._conn, sql.encode(), len(params), None, values, None, None, 0))

    def one(self, sql, *params):
        rows = self.query(sql, *params)
        return rows[0] if rows else None

    def script(self, sql):
        self._rows(exec_script(self._conn, sql.encode()))

    def close(self):
        finish(self._conn)


@contextmanager
def transaction(url):
    db = Connection(url)
    try:
        db.query("BEGIN")
        yield db
        db.query("COMMIT")
    finally:
        db.close()  # closing an open transaction rolls it back

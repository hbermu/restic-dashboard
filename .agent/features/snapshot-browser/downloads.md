# Downloads

> Any file of a snapshot downloads as itself and any directory as a zip archive, streamed straight from `restic dump`.

## Source files

- `src/server.py` — `Handler.download`
- `src/index.html` — `dlUrl`, the download links in `browse`

## Configuration used

- `?path=` — the file or directory to download

## Requirements

1. When `GET …/snapshots/<id>/download?path=<p>` is requested, the server shall look `<p>` up by listing its parent directory, treating `/` as a directory.
2. If `<p>` does not exist in the snapshot, then the server shall answer 404 `no such path in snapshot`.
3. If `<p>` is a directory, then the server shall stream `restic dump --archive zip <id> <p>` as `application/zip` named `<basename>.zip`.
4. If `<p>` is not a directory, then the server shall stream `restic dump <id> <p>` as `application/octet-stream` named `<basename>`.
5. The download of `/` shall be named `snapshot-<first 8 characters of the id>.zip`.
6. The server shall send the body with `Transfer-Encoding: chunked`, reading restic's output in chunks of at most 1 MiB, without buffering the whole download.
7. The server shall send `Content-Disposition: attachment` with an ASCII `filename` (non-ASCII characters and quotes replaced by `_`) and an RFC 5987 `filename*=UTF-8''<percent-encoded name>`.
8. If restic exits with an error before writing any byte, then the server shall answer 502 with restic's error message.
9. If restic exits with an error after the download has started, then the server shall close the connection without the terminating chunk, so the client sees an incomplete transfer, and log the error.
10. When a download ends or the client disconnects, the server shall stop the restic process.

## HTTP API

| Method | Path | Answer |
|--------|------|--------|
| GET | `/api/repos/<repo>/snapshots/<id>/download?path=/x` | the file, or the directory as a zip |

## Tests covering this

- `selftest.py` — "single file download bytes", "RFC 5987 filename", "download is chunked": requirements 4, 6, 7
- `selftest.py` — "directory download named .zip", "zip contains the file with its bytes": requirement 3
- `selftest.py` — "missing download path -> 404": requirement 2

## Non-goals

- Archive formats other than zip, or compression choices.
- Resumable downloads (`Range`) and `Content-Length`: the size is not known before restic finishes.

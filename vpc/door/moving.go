package main

import (
	"io"
	"net/http"
	"time"
)

// Time limits that follow the bytes: a large file may take hours, and a visitor who has stopped reading or sending does not stay.

const (
	stall  = 5 * time.Minute // without a single byte, then a request is given up
	linger = 5 * time.Second // for a visitor to come to an end after the agent did
)

// moving gives every piece of an answer its own limit.
type moving struct {
	http.ResponseWriter
	rc *http.ResponseController
}

func (m *moving) Write(p []byte) (int, error) {
	m.rc.SetWriteDeadline(time.Now().Add(stall))
	return m.ResponseWriter.Write(p)
}

func (m *moving) Unwrap() http.ResponseWriter { return m.ResponseWriter }

// movingBody does the same with every piece of an upload.
type movingBody struct {
	io.ReadCloser
	rc *http.ResponseController
}

func (m *movingBody) Read(p []byte) (int, error) {
	until := time.Now().Add(stall)
	m.rc.SetReadDeadline(until)
	m.rc.SetWriteDeadline(until)
	return m.ReadCloser.Read(p)
}

// drop takes what still comes after the agent has answered, for a few seconds, and throws it away. Over HTTP/1.1 net/http does that itself when a handler
// ends, but it first removes every limit of time: a visitor who sends half a file and then nothing would stay for ever.
func (m *movingBody) drop() {
	m.rc.Flush()
	m.rc.SetReadDeadline(time.Now().Add(linger))
	io.Copy(io.Discard, m.ReadCloser)
}

package catalog

import (
	"context"
	"errors"
	"io"
	"log"
	"net/http/httptest"
	"strings"
	"testing"
)

// A server the client can't check is ErrNoCertificates, in words, when the device has no CA certificates at all
// (SPEC.md 11, 8.7.2), and an ordinary bad answer when it has some: then the server is at fault, not the device.
// The server is httptest's, on the loopback interface, with a certificate no system trusts.
func TestNoCertificates(t *testing.T) {
	srv := httptest.NewUnstartedServer(nil)
	srv.Config.ErrorLog = log.New(io.Discard, "", 0) // the refused handshakes, which are the point
	srv.StartTLS()
	defer srv.Close()
	old := noSystemRoots
	t.Cleanup(func() { noSystemRoots = old })
	for _, none := range []bool{true, false} {
		noSystemRoots = func() bool { return none }
		c := NewClient(t.TempDir(), "0.1.0", Options{Sites: Sites{MeshCore: srv.URL, ZephCore: srv.URL,
			GitHub: srv.URL}})
		_, _, err := c.getJSON(context.Background(), srv.URL+"/config.json")
		switch {
		case err == nil:
			t.Fatalf("no roots %v: a server nobody can check answered", none)
		case none && (!errors.Is(err, ErrNoCertificates) || !strings.Contains(err.Error(), "no CA certificates")):
			t.Errorf("no roots: %v", err)
		case !none && (errors.Is(err, ErrNoCertificates) || !errors.Is(err, ErrBadAnswer)):
			t.Errorf("with roots: %v", err)
		}
	}
}

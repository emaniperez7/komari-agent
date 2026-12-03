package main

import (
	"os"

	"github.com/emaniperez7/komari-agent/cmd"
)

func main() {
	cmd.Execute()
	os.Exit(0)
}

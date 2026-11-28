// Generate application resources with no Qt or Node build dependency.
package main

import (
	"fmt"
	"image"
	"image/color"
	"math"
	"os"
	"strconv"
	"strings"

	"github.com/tc-hib/winres"
	"github.com/tc-hib/winres/version"
)

func main() {
	if err := generate(); err != nil {
		panic(err)
	}
}
func generate() error {
	if len(os.Args) != 2 {
		return fmt.Errorf("usage: resources MAJOR.MINOR.PATCH")
	}
	versionText := os.Args[1]
	parts := strings.Split(versionText, ".")
	if len(parts) != 3 {
		return fmt.Errorf("invalid release version: %q", versionText)
	}
	var versionNumbers [4]uint16
	for i, part := range parts {
		number, err := strconv.ParseUint(part, 10, 16)
		if err != nil {
			return fmt.Errorf("invalid version component: %w", err)
		}
		versionNumbers[i] = uint16(number)
	}
	icon := image.NewNRGBA(image.Rect(0, 0, 256, 256))
	for y := 0; y < 256; y++ {
		for x := 0; x < 256; x++ {
			// A neutral download symbol, not an Altiveil brand mark.
			dx := math.Max(math.Abs(float64(x)-127.5)-83.5, 0)
			dy := math.Max(math.Abs(float64(y)-127.5)-83.5, 0)
			if dx*dx+dy*dy > 40*40 {
				continue
			}
			shade := color.NRGBA{36, 58, 53, 255}
			fx, fy := float64(x), float64(y)
			shaft := fy >= 52 && fy <= 145 && math.Abs(fx-128) < 14
			head := fy >= 118 && fy <= 174 && math.Abs(fx-128) < 174-fy
			tray := fy >= 191 && fy <= 205 && math.Abs(fx-128) < 64
			if shaft || head || tray {
				shade = color.NRGBA{226, 241, 228, 255}
			}
			icon.SetNRGBA(x, y, shade)
		}
	}
	ico, err := winres.NewIconFromResizedImage(icon, []int{16, 24, 32, 48, 64, 128, 256})
	if err != nil {
		return err
	}
	resources := winres.ResourceSet{}
	if err = resources.SetIcon(winres.ID(1), ico); err != nil {
		return err
	}
	resources.SetManifest(winres.AppManifest{Description: "Altiveil UnityExplorer Installer", Compatibility: winres.Win10AndAbove, ExecutionLevel: winres.AsInvoker, DPIAwareness: winres.DPIPerMonitorV2, LongPathAware: true, UseCommonControlsV6: true})
	info := version.Info{FileVersion: versionNumbers, ProductVersion: versionNumbers, Type: version.App}
	for key, value := range map[string]string{version.CompanyName: "Altiveil", version.ProductName: "Altiveil UnityExplorer Installer", version.FileDescription: "Altiveil UnityExplorer Installer", version.FileVersion: versionText, version.ProductVersion: versionText, version.LegalCopyright: "Copyright 2026 Altiveil", version.OriginalFilename: "Altiveil-UnityExplorer.exe"} {
		info.Set(version.LangDefault, key, value)
	}
	resources.SetVersionInfo(info)
	output, err := os.Create("app_windows_amd64.syso")
	if err != nil {
		return err
	}
	if err = resources.WriteObject(output, winres.ArchAMD64); err != nil {
		output.Close()
		return err
	}
	return output.Close()
}

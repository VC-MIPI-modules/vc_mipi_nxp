# Version History

## v0.7.0
* New Features
  * Added a read-only V4L2 control for the sensor type and module revision
  * Added IMX568 register addresses for live ROI
  * Added support for IMX900 Rev.03 with a reduced lane speed of 1188 Mbps
  * Added initial release management tooling
* Improvements
  * Changed the CSI lanes, I/O mode and trigger mode V4L2 controls to menus
  * Improved argument validation and automatic image dimensions in `test.sh`
  * Added `camflow` support with a `v4l2-test` fallback and updated RTP streaming in `test.sh`
* Compatibility
  * Custom V4L2 control IDs have changed; applications using numeric IDs must be updated
  * The frame descriptor callback is disabled on kernels up to and including 6.0
    (already included in v0.6.0 for Kirkstone)

## v0.6.0 (Support Variscite DART-MX95)
* New Features
  * Added support for system on modules
    * Variscite DART-MX95 *(only ISI)*
  * Added support for carrier boards
    * Variscite DART-MX95 Evaluation Kits
  * Added support for board support package
    * Variscite Walnascar
* Improvements
  * Support of up to 8K Images with i.MX8M Plus via ISI
  * ISI and ISP are now simultaneously enabled on the i.MX8M Plus
* Bugfixes
  * Fix bug in Scarthgap of Adlink, Toradex and Variscite when switching 
    between RAW08/10 <-> RAW12 pixel formats

## v0.5.0 (Support Adlink LEC-IMX8MP)
* New Features
  * Scaling and digital cropping for IMX412
  * New live_roi implementation for IMX412
  * Added support for system on modules
    * Adlink LEC-IMX8MP
  * Added support for carrier boards
    * Adlink I-Pi SMARC IMX8M Plus
  * Added support for board support package
    * Adlink Scarthgap

## v0.4.0 (Restructuring, Support Scarthgap)
* Complete restructuring and introduction of the repos meta-vc-mipi and manifest-vc-bsp.
* New Features
  * Added support for board support package
    * Toradex Scarthgap
    * Variscite Scarthgap
* Added support for VC MIPI Camera Modules
  * IMX178, IMX183, IMX226
  * IMX250, IMX252, IMX264, IMX265, IMX273, IMX392
  * IMX290, IMX327, IMX462
  * IMX296, IMX297
  * IMX335
  * IMX412
  * IMX415
  * IMX565, IMX566, IMX567, IMX568
  * IMX900
  * OV9281

## v0.3.0 (Support Kirkstone)
* New Features
  * Added support for system on modules
    * Toradex Verdin iMX8M Plus
    * Toradex Verdin iMX8M Mini
    * Variscite DART-MX8M-PLUS
  * Added support for carrier boards
    * Toradex Dahlia Carrier Board
    * Variscite DART-MX8M-PLUS Evaluation Kits
  * Added support for board support package
    * Toradex Yocto Project 6.6.0
    * Variscite Kirkstone 5.15.71
  * Added support for VC MIPI Camera Modules
    * IMX290, IMX327, IMX462

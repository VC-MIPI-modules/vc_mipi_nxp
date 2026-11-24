#!/bin/bash

shopt -s extdebug

usage() {
    echo "Usage: $0 [options]                                                     "
    echo "                                                                        "
    echo "Test and demo script for i.MX8M Plus camera development.                "
    echo "                                                                        "
    echo "Supported actions:                                                      "
    echo " fps                      Runs v4l2-ctl --stream-mmap to measure fps    "
    echo " init                     Creates new ISP tuning files and restarts     "
    echo " isi                      Restarts target to activate ISI pipeline      "
    echo " isp                      Restarts target to activate ISP pipeline      "
    echo " jpg <w> <h> <f> [file]   Saves a jpg image                             "
    echo " media                    Creates svg files from media0 and media1      "
    echo " raw <w> <h> <f>          Saves a raw image                             "
    echo " restart                  Restarts imx8-isp service                     "
    echo " rtp <iw> <ih> [<cl> <ct> <cw> <ch> [<ow> <oh>]]                        "
    echo "                          Starts an image stream via RTP                "
    echo " run <w> <h> <f> <n>      Starts an image stream                        "
    echo " setup <w> <h>            Creates new ISP tuning files and restarts     "
    echo "                                                                        "
    echo " test-hmax <min> <max> <w> <h> <n>                                      "
    echo "                          Captures <n> images with hmax values from     "
    echo "                          <min> to <max> and the given size             "
    echo " test-hs-settle <min> <max> <w> <h> <n>                                 "
    echo "                          Captures <n> images with csis-hs-settle from  "
    echo "                          <min> to <max> and the given size             "
    echo " test-cam-width <min> <max> <step> <h> <n>                              "
    echo "                          Sets output image size to <max> width and     "
    echo "                          captures <n> images with camera width from    "
    echo "                          <min> to <max>                                "
    echo " test-isi-width <min> <max> <step> <h> <n>                              "
    echo "                          Captures <n> images with output and camera    "
    echo "                          image width from <min> to <max>               "
    echo " test-isp-width <min> <max> <step> <h> <n>                              "
    echo "                          Captures <n> images with output and camera    "
    echo "                          image width from <min> to <max>               "
    echo "                          For each width the isp tuning file is         "
    echo "                          changed and the imx8-isp service restared     "
    echo "                                                                        "
    echo "Supported action parameters:                                            "
    echo "  <w> <h>                 Image width and height                        "
    echo "                          When <w> or <h> is set to x, the maximum      "
    echo "                          width or height from the camera is used       "
    echo "  <iw> <ih>               Input image width and height                  "
    echo "  <cl> <ct> <cw> <ch>     Crop left, top, width and height             "
    echo "  <ow> <oh>               Output width and height (optional)            "
    echo "                          For rtp: auto-limited to max 1920x1088 while  "
    echo "                          preserving input aspect ratio                 "
    echo "  <f>                     Pixelformat [GREY, Y10, Y12, Y14,             "
    echo "                          RGGB, RG10, RG12, GBRG, GB10, GB12]           "
    echo "  <r>                     Rotation: 0:0°, 1:90°, 2:180°, 3:270°         "
    echo "  <n>                     Number of images to capture                   "
    echo "  <min> <max> <step>      Test run from min to max with stepsize        "
    echo "                                                                        "
    echo "Supported options:                                                      "
    echo " -b,      --binning         Sets binning mode                     [0-5] "
    echo " -bl,     --black_level     Sets black level in m%           [0-100000] "
    echo " -c,      --camera          Set devices by auto detection         [0-1] "
    echo " -cs,     --clk-settle      Sets csis-clk-settle                  [0-3] "
    echo " -d,      --device          Sets output video device    [/dev/video<x>] "
    echo " -dcsi,   --device-csi      Sets csi subdevice     [/dev/v4l-subdev<x>] "
    echo " -dcam,   --device-cam      Sets cam subdevice     [/dev/v4l-subdev<x>] "
    echo " -dbgcam, --debug-cam       Enables csi debug massages            [0-6] "
    echo " -dbgcsi, --debug-csi       Enables csi debug massages            [0-3] "
    echo " -dbgisi, --debug-isi       Enables isi debug massages            [0-3] "
    echo " -dbgisp, --debug-isp       Enables isp debug massages            [0-3] "
    echo " -dbggst, --debug-gst       Enables GStreamer debug massages      [0-9] "
    echo " -e,      --exposure        Sets camera exposure time in us [0-1000000] "
    echo " -f,      --format          Sets output pixelformat                     "
    echo " -fc,     --format-cam      Sets camera pixelformat                     "
    echo " -fr,     --frame-rate      Sets camera frame rate in mHz   [0-1000000] "
    echo " -g,      --gain            Sets camera gain in mdB          [0-100000] "
    echo "          --help            Show this help text                         "
    echo " -h       --host            Sets hostname or address to send images to  "
    echo " -ho      --height-offset   Sets height offset                          "
    echo " -hs,     --hs-settle       Sets csis-hs-settle                  [1-40] "
    echo " -i,      --io-mode         Sets camera io mode                   [0-5] "
    echo "          --isi             Uses the ISI device                         "
    echo "          --isp             Uses the ISP device                         "
    echo " -l,      --lanes           Sets number of lanes     [0:1L, 1:2L, 2:4L] "
    echo " -p,      --port            Sets host port number        [default 9000] "
    echo " -r,      --roi             Sets output image roi     [<l> <t> <w> <h>] "
    echo " -rcc,    --roi-crop-cam    Sets camera image crop roi[<l> <t> <w> <h>] "
    echo " -rc,     --roi-cam         Sets camera image roi     [<l> <t> <w> <h>] "
    echo " -s,      --size            Sets output image size            [<w> <h>] "
    echo " -sc,     --size-cam        Sets camera image size            [<w> <h>] "
    echo "          --scale           Sets scale factor                [0-100000] "
    echo " -sm,     --scaling-mode    Sets scaling mode                     [0-2] "
    echo " -st,     --single-trigger  Sets camera single trigger                  "
    echo "          --shift           Sets bitshift of each pixel value     [0-8] "
    echo " -t,      --trigger         Sets camera trigger mode              [0-7] "
    echo " -v,      --vt-syck-div     Sets vt-syck-div                  [0, 2, 4] "
}

media0=/dev/media0
media1=/dev/media1
camera=
device=
device_entity=
csidev=
csi_entity=
camdev=
cam_entity=
host=
port=9000
bitshift=0
wait_for_service=4
use_isp=true
width=
height=

#------------------------------------------------------------------------------
# Helper functions

acquireImage() {
    if command -v camflow >/dev/null 2>&1; then
        if [[ -n ${host} ]]; then
            camflow "v4l2src(device=${device},subdevice=${camdev},bitShift=${bitshift}) -CAM${camera}> tcpsink(ip=${host},port=${port})" -n ${1}
        else
            camflow "v4l2src(device=${device},subdevice=${camdev},bitShift=${bitshift}) -CAM${camera}>" -n ${1}
        fi
    elif [[ -n ${host} ]]; then
        v4l2-test -d ${device} -sd ${camdev} client -p 1 --ip ${host} --port ${port} --shift ${bitshift} -n ${1}
    else
        v4l2-test -d ${device} -sd ${camdev} stream -p 1 --shift ${bitshift} -n ${1}
    fi
}

check_arguments_count() {
    local arg_spec="${1:-}"
    local required_spec
    local required_count total_count actual_count

    # Required arguments are placeholders outside optional [] groups.
    required_spec=$(sed -E 's/\[[^][]*\]//g' <<< "${arg_spec}")

    required_count=$(grep -oE '<[^>]*>' <<< "${required_spec}" | wc -l)
    total_count=$(grep -oE '<[^>]*>' <<< "${arg_spec}" | wc -l)

    actual_count="${BASH_ARGC[1]:-0}"

    if [[ ${actual_count} -lt ${required_count} || ${actual_count} -gt ${total_count} ]]; then
        echo "Please give ${arg_spec}. (Use --help for more details)"
        exit 1
    fi
}

check_devices() {
    if [[ -z ${device} || -z ${csidev} || -z ${camdev} ]]; then
        set_camera 0
    fi
}

get_entity_name() {
    local entities=$(media-ctl -d ${media0} -p | grep -oP "(?<=[0-9]: )vc-mipi-cam [0-9]{1,2}-00(1a|60)")
    echo "${entities}" | while read -r entity; do
        local subdev=$(media-ctl -d ${media0} -e "${entity}")
        if [[ ${subdev} == ${1} ]]; then
            echo ${entity}
        fi
    done
}

get_entity_fcc() {
    local fcc=$(media-ctl -d ${media0} --get-v4l2 "\"${1}\":0" | grep -oE "fmt:.*/")
    echo ${fcc:4:-1}
}

get_entity_size() {
    local fcc=$(media-ctl -d ${media0} --get-v4l2 "\"${1}\":0" | grep -oE "fmt:.*/[0-9]*x[0-9]*" | \
        grep -oP "(?<=/).*")
    echo ${fcc}
}

setup_width_and_height() {
    read -r width height < <(
        media-ctl -p | awk -v ent="${cam_entity}" '
            $0 ~ "^- entity [0-9]+: " ent " " { in_ent=1; next }
            in_ent && /^- entity / { exit }
            in_ent && /crop\.bounds:/ {
            if (match($0, /crop\.bounds:\([0-9]+,[0-9]+\)\/([0-9]+)x([0-9]+)/, m)) {
                print m[1], m[2]
                exit
            }
            }
        '
    )

    if [[ ${1} != "x" ]]; then
        width=${1}
    elif [[ ${use_isp} == false && ${camera} == 1 ]]; then
        width=2048
    fi
    if [[ ${2} != "x" ]]; then
        height=${2}
    fi
}

setup_bitshift() {
    case ${1} in
    'GREY'|'RGGB'|'GBRG') set_bitshift 0 ;;
    'Y10 '|'RG10'|'GB10') set_bitshift 6 ;;
    'Y12 '|'RG12'|'GB12') set_bitshift 4 ;;
    'Y14 '|'RG14'|'GB14') set_bitshift 2 ;;
    esac
}

setup_pipeline() {
    v4l2-ctl -d ${device} --set-fmt-video width=${1},height=${2},pixelformat="${3}"
}

#------------------------------------------------------------------------------
# Main functions

set_debug_cam() {
    check_arguments_count "<debug_level>"
    dmesg -n 8
    echo ${1} > /sys/module/vc_mipi_vvcam/parameters/debug
}

set_debug_csi() {
    check_arguments_count "<debug_level>"
    dmesg -n 8
    echo ${1} > /sys/module/imx8_mipi_csi2_sam/parameters/debug
}

set_debug_isi() {
    check_arguments_count "<debug_level>"
    # echo 'file imx8-isi-cap.c +p' > /sys/kernel/debug/dynamic_debug/control
    # echo ${1} > /sys/module/imx8_isi_capture/parameters/debug
    echo ${1} > /sys/module/imx8_isi_hw/parameters/debug
}

set_debug_isp() {
    check_arguments_count "<debug_level>"
    export ISP_LOG_LEVEL=${1} 
}

set_debug_gst() {
    check_arguments_count "<debug_level>"
    # https://gstreamer.freedesktop.org/documentation/tutorials/basic/debugging-tools.html
    export GST_DEBUG=${1} 
}

get_first_media_sink() {
    local media=${1}
    local entity=${2}

    media-ctl -d "${media}" -p | awk -v ent="$entity" '
        index($0, ": " ent " (") { in_block=1; next }
        in_block && /^- entity [0-9]+:/ { exit }
        in_block && /<-/ {
            n = split($0, a, "\"")
            if (n >= 3) {
                print a[2]
                exit
            }
        }
    '
}

set_camera() {
    check_arguments_count "<camera>"
    camera=${1}
    device_entity="viv_v4l2${camera}"

    device=$(media-ctl -d ${media1} -e "${device_entity}")
    if [[ ${device} =~ "/dev/video" && ${use_isp} == true ]]; then
        local isp_entity=$(get_first_media_sink ${media1} ${device_entity})
        csi_entity="mxc-mipi-csi2.${camera}"
        cam_entity=$(get_first_media_sink ${media0} ${csi_entity})
        echo "ISP: $device_entity <- $isp_entity <- $csi_entity <- $cam_entity"
    
    else 
        device_entity="mxc_isi.${camera}.capture"
        device=$(media-ctl -d ${media0} -e "${device_entity}")
        if [[ ${device} =~ "/dev/video" ]]; then
            local isi_entity=$(get_first_media_sink ${media0} ${device_entity})
            csi_entity=$(get_first_media_sink ${media0} ${isi_entity})
            cam_entity=$(get_first_media_sink ${media0} ${csi_entity})
            echo "ISI: $device_entity <- $isi_entity <- $csi_entity <- $cam_entity"
        fi
    fi

    if [[ -z ${cam_entity} ]]; then
        echo "CAM${camera}: Not found!"
        exit 1
    fi

    csidev=$(media-ctl -d ${media0} -e "${csi_entity}")
    camdev=$(media-ctl -d ${media0} -e "${cam_entity}")
    echo "CAM${camera}: device=${device}, csidev=${csidev}, camdev=${camdev}"
}

set_device() {
    check_arguments_count "<video_device_index>"
    device=/dev/video${1}
}

set_csidev() {
    check_arguments_count "<csi_subdev_index>"
    csidev=/dev/v4l-subdev${1}
}

set_camdev() {
    check_arguments_count "<cam_subdev_index>"
    camdev=/dev/v4l-subdev${1}
}

set_host() {
    check_arguments_count "<host_name|host_address>"
    host=${1}
}

set_port() {
    check_arguments_count "<host_port>"
    port=${1}
}

set_bitshift() {
    check_arguments_count "<num_bits>"
    bitshift=${1}
}

activate() {
    check_arguments_count "<from> <to>"
    local fdtfile=
    if cat /sys/firmware/devicetree/base/compatible | grep -q "adlink"; then
        fdtfile=lec-imx8mp-vc-mipi-${2}-csi0-csi1.dtb

    elif cat /sys/firmware/devicetree/base/compatible | grep -q "toradex"; then
        sed "s/${1}/${2}/g" -i /boot/overlays.txt

    elif cat /sys/firmware/devicetree/base/compatible | grep -q "variscite"; then
        fdtfile=imx8mp-var-dart-dt8mcustomboard-vc-mipi-${2}-csi0-csi1.dtb
    fi
    if [[ ! -e /boot/${fdtfile} ]]; then
        echo "FDT file ${fdtfile} not found!"
        ls -l /boot/*vc-mipi*
        exit 1
    fi
    fw_setenv fdt_file ${fdtfile}
    reboot
}

set_format() {
    check_arguments_count "<f>"
    check_devices
    v4l2-ctl -d ${device} --set-fmt-video pixelformat="${1}"
}

set_lanes() {
    check_arguments_count "<num_lanes>"
    check_devices
    v4l2-ctl -d ${csidev} -c csi_lanes=${1}
    v4l2-ctl -d ${camdev} -c csi_lanes=${1}
}

set_height_offset() {
    check_arguments_count "<height_offset>"
    check_devices
    v4l2-ctl -d ${camdev} -c height_offset=${1}
}

set_csi_hs_settle() {
    check_arguments_count "<csi_hs_settle>"
    check_devices
    v4l2-ctl -d ${csidev} -c csi_hs_settle=${1}
}

set_csi_clk_settle() {
    check_arguments_count "<csi_clk_settle>"
    check_devices
    v4l2-ctl -d ${csidev} -c csi_clk_settle=${1}
}

set_cam_black_level() {
    check_arguments_count "<black_level>"
    check_devices
    v4l2-ctl -d ${camdev} -c black_level=${1}
}

set_cam_exposure() {
    check_arguments_count "<exposure> us"
    check_devices
    v4l2-ctl -d ${camdev} -c exposure=${1}
}

set_cam_gain() {
    check_arguments_count "<gain> mdB"
    check_devices
    v4l2-ctl -d ${camdev} -c gain=${1}
}

set_cam_trigger_mode() {
    check_arguments_count "<trigger_mode>"
    check_devices
    v4l2-ctl -d ${camdev} -c trigger_mode=${1}
}

set_cam_io_mode() {
    check_arguments_count "<io_mode>"
    check_devices
    v4l2-ctl -d ${camdev} -c io_mode=${1}
}

set_cam_frame_rate() {
    check_arguments_count "<frame_rate>"
    check_devices
    v4l2-ctl -d ${camdev} -c frame_rate=${1}
}

set_cam_single_trigger() {
    check_arguments_count ""
    check_devices
    v4l2-ctl -d ${camdev} -c single_trigger=${1}
}

set_scaling_mode() {
    check_arguments_count "<scaling_mode>"
    check_devices
    v4l2-ctl -d ${camdev} -c scaling_mode=${1}
}

set_cam_binning() {
    check_arguments_count "<binning_mode>"
    check_devices
    v4l2-ctl -d ${camdev} -c binning_mode=${1} 
}

get_size_in_tuning_file() {
    local path=/opt/imx8-isp/bin
    local tuning_file=$(cat ${path}/Sensor${1}_Entry.cfg | grep -oP "(?<=xml = \").*(?=\")")
    local size=$(cat ${path}/${tuning_file} | grep -oE -m 1 "<resolution.*resolution>" | \
        grep -oP "(?<=>)[0-9]+x[0-9]+(?=<)")
    echo ${size}
}

get_width_from_size() {
    local width=$(echo ${1} | grep -oP "[0-9]+(?=x)")
    echo ${width}
}

get_height_from_size() {
    local height=$(echo ${size} | grep -oP "(?<=x)[0-9]+")
    echo ${height}
}

init_isp() {
    check_arguments_count ""
    local ret=$(
        cd /opt/imx8-isp/bin
        ./vc-mipi-setup.sh --force init
        echo $?
    )
    if [[ ${ret} == 1 ]]; then
        exit 1
    fi
    sleep ${wait_for_service}

    set_camera 0
    local size=$(get_size_in_tuning_file ${camera})
    local width=$(get_width_from_size ${size})
    local height=$(get_height_from_size ${size})
    set_cam_size ${width} ${height}

    set_camera 1
    local size=$(get_size_in_tuning_file ${camera})
    local width=$(get_width_from_size ${size})
    local height=$(get_height_from_size ${size})
    set_cam_size ${width} ${height}
}

setup_isp() {
    check_arguments_count "<w> <h>"
    check_devices
    setup_width_and_height ${1} ${2}
    local ret=$(
        cd /opt/imx8-isp/bin
        ./vc-mipi-setup.sh --force setup-c${camera} ${width} ${height}
        echo $?
    )
    if [[ ${ret} == 1 ]]; then
        exit 1
    fi
    sleep ${wait_for_service}
    set_cam_size ${width} ${height}
}

set_selection() {
    check_arguments_count "<l> <t> <w> <h>"
    check_devices
    v4l2-ctl -d ${device} --set-selection left=${1},top=${2},width=${3},height=${4}
}

set_size() {
    check_arguments_count "<w> <h>"
    check_devices
    v4l2-ctl -d ${device} --set-fmt-video width=${1},height=${2}
}

set_cam_crop_selection() {
    check_arguments_count "<l> <t> <w> <h>"
    check_devices
    # Note: --set-subdev-selection is only for testing.
    # v4l2-ctl -d ${camdev} --set-subdev-selection target=crop,left=${1},top=${2},width=${3},height=${4}
    entity=$(get_entity_name ${camdev})
    media-ctl -d ${media0} --set-v4l2 "\"${entity}\":0[crop:(${1},${2})/${3}x${4}]"
}

set_cam_selection() {
    check_arguments_count "<l> <t> <w> <h>"
    check_devices
    # Note: --set-subdev-selection is only for testing.
    # v4l2-ctl -d ${camdev} --set-subdev-selection target=compose,left=${1},top=${2},width=${3},height=${4}
    entity=$(get_entity_name ${camdev})
    media-ctl -d ${media0} --set-v4l2 "\"${entity}\":0[compose:(${1},${2})/${3}x${4}]"
}

set_cam_size() {
    check_arguments_count "<w> <h>"
    check_devices
    # Note: --set-subdev-fmt is only for testing.
    # v4l2-ctl -d ${camdev} --set-subdev-fmt width=${1},height=${2}
    entity=$(get_entity_name ${camdev})
    fcc=$(get_entity_fcc "${entity}")
    media-ctl -d ${media0} --set-v4l2 "\"${entity}\":0[fmt:${fcc}/${1}x${2}]"
}

set_scale() {
    check_arguments_count "<scale>"
    check_devices
    v4l2-ctl -d ${camdev} -c scale=${1}
}

set_vt_syck_div() {
    check_arguments_count "<divider>"
    check_devices
    v4l2-ctl -d ${camdev} -c vt_syck_div=${1}
}

# Note: --set-subdev-fmt is only for testing.
# set_cam_subdev_fmt() {
#     check_arguments_count "<f>"
#
#     local code=
#     case ${1} in
#     GREY) code=0x2001 ;; 
#     Y10)  code=0x200a ;;
#     Y12)  code=0x2013 ;;
#     Y14)  code=0x202d ;;
#     RGGB) code=0x3014 ;;
#     RG10) code=0x300f ;;
#     RG12) code=0x3012 ;;
#     GBRG) code=0x3013 ;;
#     GB10) code=0x300e ;;
#     GB12) code=0x3010 ;;
#     *) echo "Pixelformat not supported!"; exit 1
#     esac
#
#     v4l2-ctl -d ${camdev} --set-subdev-fmt code=${code}
# }

set_cam_format() {
    check_arguments_count "<f>"
    check_devices

    local fcc=
    case ${1} in
    GREY) fcc=Y8_1X8 ;;
    Y10)  fcc=Y10_1X10 ;;
    Y12)  fcc=Y12_1X12 ;;
    Y14)  fcc=Y14_1X14 ;;
    RGGB) fcc=SRGGB8_1X8 ;;
    RG10) fcc=SRGGB10_1X10 ;;
    RG12) fcc=SRGGB12_1X12 ;;
    GBRG) fcc=SGBRG8_1X8 ;;
    GB10) fcc=SGBRG10_1X10 ;;
    GB12) fcc=SGBRG12_1X12 ;;
    *) echo "Pixelformat not supported!"; exit 1
    esac

    local entity=$(get_entity_name ${camdev})
    local size=$(get_entity_size "${entity}")
    media-ctl -d ${media0} --set-v4l2 "\"${entity}\":0[fmt:${fcc}/${size}]"
}

restart_service() {
    check_arguments_count ""
    systemctl restart imx8-isp
    sleep ${wait_for_service}
}

run() {
    check_arguments_count "<w> <h> <f> <n>"
    check_devices
    setup_width_and_height ${1} ${2}
    setup_bitshift "${3}"
    setup_pipeline ${width} ${height} "${3}"
    acquireImage ${4}
}

run_rtp()
{
    check_arguments_count "<iw> <ih> [<cl> <ct> <cw> <ch> <ow> <oh>]"
    check_devices
    setup_width_and_height ${1} ${2}
    setup_pipeline ${width} ${height} "YUYV"

    local in_width=${width}
    local in_height=${height}
    local crop_left=${3:-0}
    local crop_top=${4:-0}
    local crop_width=${5:-${width}}
    local crop_height=${6:-${height}}
    local out_width=${7:-${width}}
    local out_height=${8:-${height}}
    local requested_out_width=${7:-}
    local requested_out_height=${8:-}

    # vpuenc_h264 supports a maximum output size of 1920x1088.
    # If output size is missing or too large, scale proportionally and preserve
    # the input aspect ratio.
    local max_out_width=1920
    local max_out_height=1088
    if [[ -z ${requested_out_width} || -z ${requested_out_height} || \
          ${out_width} -gt ${max_out_width} || ${out_height} -gt ${max_out_height} ]]; then

        if (( max_out_width * in_height <= max_out_height * in_width )); then
            out_width=${max_out_width}
            out_height=$(( in_height * max_out_width / in_width ))
        else
            out_height=${max_out_height}
            out_width=$(( in_width * max_out_height / in_height ))
        fi

        if (( out_width < 1 )); then out_width=1; fi
        if (( out_height < 1 )); then out_height=1; fi

        if [[ -z ${requested_out_width} || -z ${requested_out_height} ]]; then
            echo "RTP output size not fully specified; auto-set to ${out_width}x${out_height} (input aspect ratio, max ${max_out_width}x${max_out_height})."
        else
            echo "RTP output size ${requested_out_width}x${requested_out_height} exceeds encoder limit; auto-set to ${out_width}x${out_height} (input aspect ratio, max ${max_out_width}x${max_out_height})."
        fi
    fi

    (( crop_right = in_width - crop_left - crop_width ))
    (( crop_bottom = in_height - crop_top - crop_height ))
    local rotation=0

    echo "in   width:${in_width}, height:${in_height}"
    echo "crop left:${crop_left}, top:${crop_top}, width:${crop_width}, height:${crop_height}"
    echo "     right:${crop_right}   , bottom:${crop_bottom}"
    echo "out  width:${out_width}, height:${out_height}"

    # export GST_DEBUG=videobox:5,imxvideoconvert_g2d:5
    if [[ ${use_isp} == true ]]; then
        gst-launch-1.0 v4l2src device=${device} ! \
            video/x-raw,width=${in_width},height=${in_height},format=YUY2 ! \
            videobox name=vb top=${crop_top} bottom=${crop_bottom} left=${crop_left} right=${crop_right} ! \
            imxvideoconvert_g2d ! \
            video/x-raw,width=${out_width},height=${out_height} ! \
            vpuenc_h264 ! \
            rtph264pay pt=96 ! \
            udpsink host=${host} port=${port}
    else
        gst-launch-1.0 v4l2src device=${device} ! \
            video/x-raw,width=${in_width},height=${in_height},format=GRAY8 ! \
            videoconvert ! \
            videobox name=vb top=${crop_top} bottom=${crop_bottom} left=${crop_left} right=${crop_right} ! \
            imxvideoconvert_g2d ! \
            video/x-raw,width=${out_width},height=${out_height} ! \
            vpuenc_h264 ! \
            rtph264pay pt=96 ! \
            udpsink host=${host} port=${port}
    fi
}

test_fps() {
    check_arguments_count ""
    check_devices
    v4l2-ctl -d ${device} --stream-mmap
}

test_hs_settle() {
    check_arguments_count "<min> <max> <w> <h> <n>"
    check_devices
    setup_width_and_height ${3} ${4}
    v4l2-ctl -d ${device} --set-fmt-video width=${width},height=${height}
    for ((hs_settle = ${1} ; hs_settle <= ${2} ; hs_settle++)); do
        echo 
        echo "--- TEST csis-hs-settle ${hs_settle} ------------------------"
        v4l2-ctl -d ${csidev} -c csi_hs_settle=${hs_settle}
        acquireImage ${5}
        echo "----------------------------------------------------------"
    done
}

test_hmax() {
    check_arguments_count "<min> <max> <w> <h> <n>"
    check_devices
    setup_width_and_height ${3} ${4}   
    v4l2-ctl -d ${device} --set-fmt-video width=${width},height=${height}
    for ((hmax = ${1} ; hmax <= ${2} ; hmax++)); do
        echo 
        echo "--- TEST hmax ${hmax} --------------------------------------"
        v4l2-ctl -d ${camdev} -c hmax_overwrite=${hmax}
        acquireImage ${5}
        echo "----------------------------------------------------------"
    done
}

test_cam_width() {
    check_arguments_count "<min> <max> <step> <h> <n>"
    check_devices
    v4l2-ctl -d ${device} --set-fmt-video width=${2},height=${4}
    for ((width = ${1} ; width <= ${2} ; width+=${3})); do
        echo 
        echo "--- TEST cam width ${width} -----------------------------------"
        set_cam_size ${width} ${4}
        acquireImage ${5}
        echo "----------------------------------------------------------"
    done
}

test_isi_width() {
    check_arguments_count "<min> <max> <step> <h> <n>"
    check_devices
    for ((width = ${1} ; width <= ${2} ; width+=${3})); do
        echo 
        echo "--- TEST cam width ${width} -----------------------------------"
        v4l2-ctl -d ${device} --set-fmt-video width=${width},height=${4}
        set_cam_size ${width} ${4}
        acquireImage ${5}
        echo "----------------------------------------------------------"
    done
}

test_isp_width() {
    check_arguments_count "<min> <max> <step> <h> <n>"
    check_devices
    for ((width = ${1} ; width <= ${2} ; width+=${3})); do
        echo 
        echo "--- TEST isp width ${width} ----------------------------------"
        setup_isp ${width} ${4}
        v4l2-ctl -d ${device} --set-fmt-video width=${width},height=${4}
        set_cam_size ${width} ${4}
        acquireImage ${5}
        echo "----------------------------------------------------------"
    done
}

save_raw() {
    check_arguments_count "<w> <h> <f>"
    check_devices
    setup_width_and_height ${1} ${2}
    setup_pipeline ${width} ${height} "${3}"
    filename=VC_$(date '+%Y%m%d_%H%M%S')_${width}x${height}.raw
    v4l2-ctl -d ${device} --stream-mmap --stream-count=1 --stream-to=${filename}
}

save_jpg() {
    check_arguments_count "<w> <h> <f> [file]"
    check_devices
    setup_width_and_height ${1} ${2}
    setup_bitshift "${3}"
    setup_pipeline ${width} ${height} "${3}"
    filename="${4}"

    if [[ -z ${filename} || ${filename} == "x" ]]; then
        filename="VC_$(date '+%Y%m%d_%H%M%S')_${width}x${height}.jpg"
    fi
    if command -v camflow >/dev/null 2>&1; then
        camflow "v4l2src(device=${device},subdevice=${camdev},bitShift=${bitshift}) -> filesink(file=${filename})" -n 1
    else
        gst-launch-1.0 \
                v4l2src device=${device} num-buffers=1 ! \
                "video/x-raw,width=${width},height=${height},format=YUY2" ! \
                jpegenc quality=100 ! \
                multifilesink max-files=1 location=${filename}
    fi
}

save_media() {
    if [[ -e /dev/media0 ]]; then
        media-ctl -d /dev/media0 --print-dot > media0.dot
    fi
    if [[ -e /dev/media1 ]]; then
        media-ctl -d /dev/media1 --print-dot > media1.dot
    fi
    echo "Convert dot files with:"
    echo "$ dot -Tsvg media0.dot > media0.svg"
}

while [ $# != 0 ] ; do
    option=${1}
    shift

    case ${option} in
    -b|--binning)
        set_cam_binning ${1}
        shift
        ;;
    -bl|--black_level)
        set_cam_black_level ${1}
        shift
        ;;
    -c|--camera)
        set_camera ${1}
        shift
        ;;
    -cs|--clk-settle)
        set_csi_clk_settle ${1}
        shift
        ;;
    -d|--device)
        set_device ${1}
        shift
        ;;
    -dcsi|--device-csi)
        set_csidev ${1}
        shift
        ;;
    -dcam|--device-cam)
        set_camdev ${1}
        shift
        ;;
    -dbgcam|--debug-cam)
        set_debug_cam ${1}
        shift
        ;;
    -dbgcsi|--debug-csi)
        set_debug_csi ${1}
        shift
        ;;
    -dbgisi|--debug-isi)
        set_debug_isi ${1}
        shift
        ;;
    -dbgisp|--debug-isp)
        set_debug_isp ${1}
        shift
        ;;
    -dbggst|--debug-gst)
        set_debug_gst ${1}
        shift
        ;;
    -e|--exposure)
        set_cam_exposure ${1}
        shift
        ;;
    -f|--format)
        set_format "${1}"
        shift
        ;;
    -fc|--format-cam)
        set_cam_format ${1}
        shift
        ;;
    -fr|--frame-rate)
        set_cam_frame_rate ${1}
        shift
        ;;
    fps)
        test_fps
        ;;
    -g|--gain)
        set_cam_gain ${1}
        shift
        ;;
    -h|--host)
        set_host ${1}
        shift
        ;;
    --help)
        usage
        exit 0
        ;;
    -i|--io-mode)
        set_cam_io_mode ${1}
        shift
        ;;
    -ho|--height-offset)
        set_height_offset ${1}
        shift
        ;;
    -hs|--hs-settle)
        set_csi_hs_settle ${1}
        shift
        ;;
    init)
        init_isp
        ;;
    isi)
        activate isp isi
        ;;
    --isi)
        use_isp=false
        ;;
    isp)
        activate isi isp
        ;;
    --isp)
        use_isp=true
        ;;
    jpg)
        if [[ $# -ge 4 ]]; then
            save_jpg ${1} ${2} ${3} ${4}
            shift; shift; shift; shift;
        else
            save_jpg ${1} ${2} ${3}
            shift; shift; shift;
        fi
        ;;
    -l|--lanes)
        set_lanes ${1}
        shift
        ;;
    media)
        save_media
        ;;
    -p|--port)
        set_port ${1}
        shift
        ;;
    -r|--roi)
        set_selection ${1} ${2} ${3} ${4}
        shift; shift; shift; shift
        ;;
    -rcc|--roi-crop-cam)
        set_cam_crop_selection ${1} ${2} ${3} ${4}
        shift; shift; shift; shift
        ;;
    -rc|--roi-cam)
        set_cam_selection ${1} ${2} ${3} ${4}
        shift; shift; shift; shift
        ;;
    raw)
        save_raw ${1} ${2} "${3}"
        shift; shift; shift
        ;;
    restart)
        restart_service
        ;;
    run)
        run ${1} ${2} "${3}" ${4}
        shift; shift; shift; shift
        ;;
    rtp)
        run_rtp ${1} ${2} ${3} ${4} ${5} ${6} ${7} ${8}
        shift; shift; shift; shift; shift; shift; shift; shift
        ;;
    -s|--size)
        set_size ${1} ${2}
        shift; shift
        ;;
    -sc|--size-cam)
        set_cam_size ${1} ${2}
        shift; shift
        ;;
    --scale)
        set_scale ${1}
        shift
        ;;
    -st|--single-trigger)
        set_cam_single_trigger
        ;;
    -sm|--scaling-mode)
        set_scaling_mode ${1}
        shift
        ;;
    setup)
        setup_isp ${1} ${2}
        shift; shift
        ;;
    --shift)
        set_bitshift ${1}
        shift
        ;;
    -t|--trigger)
        set_cam_trigger_mode ${1}
        shift
        ;;
    -v|--vt-syck-div)
        set_vt_syck_div ${1}
        shift
        ;;
    test-hmax)
        test_hmax ${1} ${2} ${3} ${4} ${5}
        shift; shift; shift; shift; shift
        ;;
    test-hs-settle)
        test_hs_settle ${1} ${2} ${3} ${4} ${5}
        shift; shift; shift; shift; shift
        ;;
    test-cam-width)
        test_cam_width ${1} ${2} ${3} ${4} ${5}
        shift; shift; shift; shift; shift
        ;;
    test-isi-width)
        test_isi_width ${1} ${2} ${3} ${4} ${5}
        shift; shift; shift; shift; shift
        ;;
    test-isp-width)
        test_isp_width ${1} ${2} ${3} ${4} ${5}
        shift; shift; shift; shift; shift
        ;;
    x)
        source test.cfg
        ;;
    *)
        echo "Unknown option: ${option}"
        exit 1
        ;;
    esac
done

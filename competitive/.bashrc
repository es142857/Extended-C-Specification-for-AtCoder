alias bo='/home/soyuz/competitive/sh/bo.sh'

cp() {
    local limit_pattern='^(-t|[0-9]+(\.[0-9]+)?)$'
    if [[ $# -eq 0 ||
          ( $# -eq 1 && ( "$1" == "-a" || "$1" =~ $limit_pattern ) ) ||
          ( $# -eq 2 && ( ( "$1" == "-a" && "$2" =~ $limit_pattern ) ||
                          ( "$2" == "-a" && "$1" =~ $limit_pattern ) ) ) ]]; then
        /home/soyuz/competitive/sh/cp.sh "$@"
    else
        /usr/bin/cp "$@"
    fi
}

init() {
    /home/soyuz/competitive/sh/init.sh
}

gen() {
    python3 generator.py > in.txt
}

#!/bin/bash

ROOT=/mnt/projects/non-tech/gu

function run_pandoc {
    num=$1

    pushd "${ROOT}/translation/ru/volume ${num}"
        pandoc --file-scope --split-level=2 --toc --toc-depth=2 \
            -M title="Преподобный Гу. Том ${num}" -M lang=ru     $(ls *.md | sort -n) -o ${ROOT}/gu-tom-${num}.epub
    popd
}

run_pandoc 1
run_pandoc 2
run_pandoc 3

run_pandoc 4
run_pandoc 5
run_pandoc 6

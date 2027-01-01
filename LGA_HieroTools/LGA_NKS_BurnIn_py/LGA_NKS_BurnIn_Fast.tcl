# LGA_NKS_BurnIn_Fast.tcl v1.00 | Lega
# Motor de LGA BurnIn en TCL 8.4, el de Nuke (sin lassign ni apply). Lo registra LGA_NKS_BurnIn_Fast.py, una vez por sesion.
# Los mensajes de los Text2 son [lga_bi <capa> <config.tabla> <rev>]: la primera capa que Nuke evalua en un cuadro
# arma las nueve y las demas leen el resultado. Medidas en unidades de la fuente (2048 = 1 em).

proc lga_bi {lay id {rev 0}} {
    global lga_bm lga_bk
    set k "$id|$rev|[frame]|[metadata input/filename]|[metadata input/frame]"
    if {![info exists lga_bm(k)] || $lga_bm(k) ne $k} {
        foreach {cfg lga_bk} [concat [split $id .] {{} {}}] break
        # Lo que se dibuja sin su configuracion o su tabla (un proyecto recien abierto) queda anotado para dibujarlo otra vez.
        set hay [info exists ::lga_bc_${cfg}(fs)]
        if {!$hay || ($lga_bk ne "" && ![info exists ::lga_bt($lga_bk)])} {
            set lga_bm(sin) 1
            catch { set ::lga_bx($id|[expr {int($rev)}]) 1 }
            if {!$hay} { return " " }
        }
        if {[catch {lga_bi_calc $cfg} r]} { set lga_bm(err) $r; set r {} }
        set lga_bm(v) $r
        set lga_bm(k) $k
        incr lga_bm(n)
    }
    set r [lindex $lga_bm(v) $lay]
    if {$r eq ""} { return " " }
    return $r
}

# Nuke redondea cada avance y cada kerning a pixeles enteros del tamano de letra s (medido en el visor): todo va en
# pixeles enteros y las potencias de 2 se eligen por lo que de verdad miden a ese tamano.
proc lga_bi_pasos {s} {
    global lga_bps
    for {set i 14} {$i >= 0} {incr i -1} {
        set v [expr {(1 << $i) * $s / 2048.0}]
        set a [expr {int(floor($v + 0.5))}]
        if {$a > 0} { lappend ad [list $a [format %c [expr {0xE000 + $i}]] [format %c [expr {0xE010 + $i}]]] }
        if {$s < 25} { set v [expr {$v * $s / 25.0}] }
        set a [expr {-int(floor(0.5 - $v))}]
        if {$a > 0} { lappend at [list $a "[format %c [expr {0xE030 + $i}]]\uE020"] }
    }
    set lga_bps($s,+) $ad; set lga_bps($s,-) $at
}

# mueve la pluma n px (negativo: hacia atras) en un texto de tamano s
proc lga_bi_mv {s n} {
    global lga_bmv lga_bps
    if {[info exists lga_bmv($s,$n)]} { return $lga_bmv($s,$n) }
    if {![info exists lga_bps($s,+)]} { lga_bi_pasos $s }
    set a [expr {abs($n)}]; set o ""
    foreach e $lga_bps($s,[expr {$n > 0 ? "+" : "-"}]) {
        set v [lindex $e 0]
        while {$a >= $v} { append o [lindex $e 1]; incr a [expr {-$v}] }
    }
    if {[array size lga_bmv] > 5000} { array unset lga_bmv }
    set lga_bmv($s,$n) $o
}

# relleno de n px de ancho y el alto del panel. El glifo se solapa un 3 % del alto hacia la izquierda.
proc lga_bi_fill {s n} {
    global lga_bfi lga_bps
    if {$n <= 0} { return [lga_bi_mv $s $n] }
    if {[info exists lga_bfi($s,$n)]} { return $lga_bfi($s,$n) }
    if {![info exists lga_bps($s,+)]} { lga_bi_pasos $s }
    set a $n; set o ""
    foreach e $lga_bps($s,+) {
        set v [lindex $e 0]
        while {$a >= $v} { append o [lindex $e 2]; incr a [expr {-$v}] }
    }
    if {[array size lga_bfi] > 5000} { array unset lga_bfi }
    set lga_bfi($s,$n) $o
}

# {margen izquierdo, ancho de la tinta, avance} en px de un texto. Los digitos miden todos como el 0.
proc lga_bi_med {st fs s} {
    global lga_bw lga_ba
    regsub -all {[0-9]} $s 0 t
    if {[info exists lga_bw($st,$fs,$t)]} { return $lga_bw($st,$fs,$t) }
    set e [expr {$fs / 2048.0}]; set adv 0; set l 0; set r 0; set i 0
    foreach c [split $t ""] {
        scan $c %c u
        set m [expr {[info exists lga_ba($st,$u)] ? $lga_ba($st,$u) : {1024 0 0}}]
        if {!$i} { set l [expr {[lindex $m 1] * $e}] }
        incr adv [expr {int(floor([lindex $m 0] * $e + 0.5))}]; set r [expr {[lindex $m 2] * $e}]; incr i
    }
    if {[array size lga_bw] > 4000} { array unset lga_bw }
    set lga_bw($st,$fs,$t) [list $l [expr {$adv - $l - $r}] $adv]
}

proc lga_bi_codec {fn} {
    global lga_bcd
    set n [metadata exr/compressionName]
    if {$n ne ""} {
        if {[string match -nocase DWA* $n]} {
            set l [metadata exr/dwaCompressionLevel]
            if {$l ne "" && $l != 0} { catch { set l [format %g $l] }; return "$n $l" }
        }
        return $n
    }
    if {[info exists lga_bcd($fn)]} { return $lga_bcd($fn) }
    set v ""
    foreach k [lsort [metadata keys]] {
        if {[string match -nocase *codec_name $k] || [string match -nocase */codec $k] || [string match -nocase *compressor $k]} {
            set v [string trim [metadata $k]]
            if {$v ne ""} break
        }
    }
    if {[array size lga_bcd] > 2000} { array unset lga_bcd }
    set lga_bcd($fn) $v
}

# Texto libre: se resuelven los [metadata ...] que haya escrito el usuario; si no es TCL valido va tal cual.
proc lga_bi_libre {s} {
    if {[string first "\[" $s] >= 0 && ![catch { uplevel #0 [list subst -nobackslashes -novariables $s] } r]} { return $r }
    return $s
}

# Valor de un campo en un solo renglon. Un dato ausente o ilegible deja vacio ese campo y nada mas.
proc lga_bi_texto {cv f fn} {
    if {[catch { lga_bi_campo $cv $f $fn } v]} { set ::lga_bm(err) "$f: $v"; return "" }
    return [string map {\r\n " " \n " " \r " "} $v]
}

# lga_bk: tabla del efecto que se esta armando (lga_bcs_<k> colorspace, lga_btk_<k> tracks, lga_bp_<k> aPlate por tramos de 64).
proc lga_bi_campo {cv f fn} {
    upvar #0 $cv c
    global lga_bk
    upvar #0 lga_bcs_$lga_bk lga_bcs lga_btk_$lga_bk lga_btk
    switch -- $f {
        clip    { return [metadata hiero/clip] }
        cspace  { set k [metadata hiero/clip]; return [expr {[info exists lga_bcs($k)] ? $lga_bcs($k) : ""}] }
        res     { set w [metadata input/width]; set h [metadata input/height]; if {$w eq "" || $h eq ""} { return "" }; return "[expr {int($w)}]x[expr {int($h)}]" }
        frame   { set v [metadata input/frame]; return [expr {$v eq "" ? "" : "$c(lf)$v"}] }
        tc      { set v [metadata input/timecode]; return [expr {$v eq "" ? "" : "$c(lt)$v"}] }
        fps     { set v [metadata input/frame_rate]; if {$v eq ""} { return "" }; return "[format %g $v] fps" }
        track   {
            set k [metadata hiero/clip]
            if {![info exists lga_btk($k)]} {
                # Un script exportado no tiene tabla, pero Hiero le escribe el track en la metadata.
                set v [metadata hiero/track]
                return [expr {$v eq "" ? "" : "$c(lk)$v"}]
            }
            set fr [frame]
            foreach e $lga_btk($k) { if {[lindex $e 1] <= $fr && $fr <= [lindex $e 2]} { return "$c(lk)[lindex $e 0]" } }
            return "$c(lk)[lindex $lga_btk($k) 0 0]"
        }
        date    { return [lindex [split [metadata input/mtime] " "] 0] }
        codec   { return [lga_bi_codec $fn] }
        custom1 - custom2 { return [lga_bi_libre $c($f)] }
    }
    return ""
}

# 1 si el campo coincide con el objetivo; ante la duda, 1
proc lga_bi_ok {cv f fn} {
    upvar #0 $cv c
    global lga_bk
    upvar #0 lga_bp_$lga_bk lga_bp
    switch -- $f {
        res {
            if {[lsearch -exact $c(ext) [string tolower [string range [file extension $fn] 1 end]]] < 0} { return 1 }
            return [expr {[lsearch -exact $c(res) "[expr {int([metadata input/width])}]x[expr {int([metadata input/height])}]"] >= 0}]
        }
        fps {
            set t $c(fps)
            if {$t eq ""} { set t [metadata hiero/sequence/frame_rate] }
            if {$t eq ""} { return 1 }
            return [expr {abs([metadata input/frame_rate] - $t) < 0.001}]
        }
        tc {
            set fr [expr {int([frame])}]
            set b [expr {$fr / 64}]
            if {![info exists lga_bp($b)]} { return 1 }
            foreach e $lga_bp($b) {
                foreach {a z ini vel} $e break
                if {$a <= $fr && $fr <= $z} {
                    if {[scan [metadata input/timecode] {%d:%d:%d%*[:;]%d} h m s q] != 4} { return 1 }
                    set base [expr {int(floor([metadata input/frame_rate] + 0.5))}]
                    return [expr {(($h * 60 + $m) * 60 + $s) * $base + $q == $ini + int(floor(($fr - $a) * $vel + 0.5))}]
                }
            }
        }
    }
    return 1
}

proc lga_bi_calc {id} {
    set cv lga_bc_$id
    upvar #0 $cv c
    set fn [metadata input/filename]
    if {$fn eq ""} { return {} }
    set fs $c(fs); set h $c(h); set pad $c(pad); set g $c(g); set st $c(st); set W $c(W)
    set hb $c(hb)
    set out {}
    array set viv {t 0 b 0 l 0 r 0}; set ladoL 0; set ladoR 0
    foreach lienzo $c(lienzos) {
        foreach {n k slots} $lienzo break
        array unset T; array unset B; array unset R
        foreach slot $slots {
            foreach {vk hk ax borde lineas} $slot break
            set live {}
            foreach ln $lineas {
                set l {}
                foreach f $ln {
                    if {![info exists t($f)]} { set t($f) [lga_bi_texto $cv $f $fn] }
                    if {$t($f) ne ""} { lappend l $f }
                }
                if {[llength $l]} { lappend live $l }
            }
            set m [llength $live]
            if {!$m} continue
            if {$m > $viv($borde)} { set viv($borde) $m }
            set i 0
            foreach l $live {
                switch -- $vk {
                    t { set li [expr {$i * $k}] }
                    b { set li [expr {$n - ($m - 1 - $i) * $k}] }
                    m { set li [expr {($n - ($m - 1) * $k) / 2 + $i * $k}] }
                }
                incr i
                set tot [expr {-$g}]
                foreach f $l {
                    set md($f) [lga_bi_med $st $fs $t($f)]
                    set w($f) [expr {[lindex $md($f) 1] + 2.0 * $pad}]
                    set tot [expr {$tot + $w($f) + $g}]
                }
                switch -- $hk { l { set x $ax } r { set x [expr {$ax - $tot}] } c { set x [expr {$ax - $tot / 2.0}] } }
                if {$borde eq "l" && $tot > $ladoL} { set ladoL $tot }
                if {$borde eq "r" && $tot > $ladoR} { set ladoR $tot }
                foreach f $l {
                    set px [expr {int(floor($x + $pad - [lindex $md($f) 0] + 0.5))}]
                    set fin [expr {$px + [lindex $md($f) 2]}]
                    if {[catch { lga_bi_ok $cv $f $fn } ok]} { set ok 1 }
                    if {$ok} {
                        append T($li) [lga_bi_mv $fs [expr {$px - ([info exists pt($li)] ? $pt($li) : 0)}]] $t($f); set pt($li) $fin
                    } else {
                        append R($li) [lga_bi_mv $fs [expr {$px - ([info exists pr($li)] ? $pr($li) : 0)}]] $t($f); set pr($li) $fin
                    }
                    if {$c(modo) == 0} {
                        set bx [expr {int(floor($x + 0.5))}]; set bw [expr {int(floor($x + $w($f) + 0.5)) - $bx}]
                        append B($li) [lga_bi_mv $hb [expr {$bx - ([info exists pb($li)] ? $pb($li) : 0)}]]
                        set cap $c(cap); set lim [expr {int($w($f) / $h * 100)}]
                        if {$cap > $lim} { set cap $lim }
                        if {$cap < 6} { append B($li) [lga_bi_mv $hb $c(ov)] [lga_bi_fill $hb [expr {$bw - $c(ov)}]] } else {
                            set cw [expr {int(floor(int(10.24 * $cap + 0.5) * $hb / 2048.0 + 0.5))}]
                            append B($li) [format %c [expr {0xE100 + $cap}]] [lga_bi_fill $hb [expr {$bw - 2 * $cw}]] [format %c [expr {0xE200 + $cap}]]
                        }
                        set pb($li) [expr {$bx + $bw}]
                    }
                    set x [expr {$x + $w($f) + $g}]
                }
            }
        }
        array unset pt; array unset pr; array unset pb
        set lienzosal [list $n]
        foreach v {T B R} {
            upvar 0 $v A
            if {![array size A]} { lappend lienzosal ""; continue }
            set s ""
            for {set i 0} {$i <= $n} {incr i} {
                if {$i} { append s "\n" }
                append s [expr {[info exists A($i)] ? $A($i) : " "}]
            }
            lappend lienzosal $s
        }
        lappend out [lindex $lienzosal 1] [lindex $lienzosal 2] [lindex $lienzosal 3]
    }
    if {$c(modo) == 1} { lset out 1 [lga_bi_banda $cv viv $ladoL $ladoR] }
    return $out
}

# barra de ancho an desde x0 con el glifo g de gw unidades; deja la pluma en 0
proc lga_bi_barra {s ov x0 an g gw} {
    set w [expr {int(floor($gw * $s / 2048.0 + 0.5))}]
    set o [lga_bi_mv $s [expr {$x0 + $ov}]]; set x $ov
    while {$x + $w < $an} { append o $g; incr x $w }
    return "$o[lga_bi_mv $s [expr {$an - $w - $x}]]$g[lga_bi_mv $s [expr {-($x0 + $an)}]]"
}

# modo Band: las franjas de los cuatro bordes en un solo mensaje (una sola forma, sin opacidad doble)
proc lga_bi_banda {cv vivn ladoL ladoR} {
    upvar #0 $cv c; upvar $vivn viv
    foreach {n k} [lindex $c(lienzos) 0] break
    set h $c(h); set s $c(hb); set ov $c(ov); set m $c(m); set iy $c(iy); set W [expr {int($c(W))}]
    set an [expr {$W + 12}]; set x0 -6
    set fila "[lga_bi_mv $s [expr {$x0 + $ov}]][lga_bi_fill $s [expr {$an - $ov}]][lga_bi_mv $s [expr {-($x0 + $an)}]]"
    set dn [expr {int(($iy + $m + 6) / $h * 100 + 0.5)}]; if {$dn > 900} { set dn 900 }
    set up [expr {int($m / $h * 100 + 0.5)}]
    if {$viv(b)} {
        set a [expr {$n - ($viv(b) - 1) * $k}]
        for {set i $a} {$i <= $n} {incr i} { append A($i) $fila }
        append A($n) [lga_bi_barra $s $ov $x0 $an [format %c [expr {0xE400 + $dn}]] 8192]
        append A($a) [lga_bi_barra $s $ov $x0 $an [format %c [expr {0xE800 + 100 + $up}]] 8192]
    }
    if {$viv(t)} {
        set z [expr {($viv(t) - 1) * $k}]
        for {set i 0} {$i <= $z} {incr i} { append A($i) $fila }
        append A(0) [lga_bi_barra $s $ov $x0 $an [format %c [expr {0xE800 + 100 + $dn}]] 8192]
        append A($z) [lga_bi_barra $s $ov $x0 $an [format %c [expr {0xE400 + $up}]] 8192]
    }
    foreach {v lado} [list l $ladoL r $ladoR] {
        if {!$viv($v)} continue
        if {$c(girado)} { set an [expr {$viv($v) * $c(p) - $c(vg) + 2 * $m + $c(ix)}] } else { set an [expr {$lado + 2 * $m + $c(ix)}] }
        set an [expr {int(floor($an + 0.5))}]; set x0 [expr {$v eq "l" ? -6 : $W - $an}]; incr an 6
        set f "[lga_bi_mv $s [expr {$x0 + $ov}]][lga_bi_fill $s [expr {$an - $ov}]][lga_bi_mv $s [expr {-($x0 + $an)}]]"
        for {set i 0} {$i <= $n} {incr i} { append A($i) $f }
        set p [expr {int(ceil(($iy + $m + 6) / $h * 20))}]; if {$p > 180} { set p 180 }
        append A(0) [lga_bi_barra $s $ov $x0 $an [format %c [expr {0xED00 + 20 + $p}]] 1024]
        append A($n) [lga_bi_barra $s $ov $x0 $an [format %c [expr {0xEC00 + $p}]] 1024]
    }
    if {![array exists A]} { return "" }
    set o ""
    for {set i 0} {$i <= $n} {incr i} { if {$i} { append o "\n" }; append o [expr {[info exists A($i)] ? $A($i) : " "}] }
    return $o
}

set lga_bm(n) 0
set lga_bm(err) ""
set lga_bm(sin) 0
set lga_bk ""

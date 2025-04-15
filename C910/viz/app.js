// Original JSON file as uploaded by user
gSimTrace = {}

// Mapping of instruction addresses to DOM elements for highlighting
gInsnRows = {}

// Mapping of instruction addresses to instruction JSON objects
gInsns = {}

// Expanded version of gSimTrace.fullState for symbol search
gDisplayedBuffer = undefined
gStateIsExpanded = false
gExpandedState = {
    "vals": [],
    "taints": []
}

// Address at which fuzzer code starts
const FUZZER_CODE_ADDR = 0x6000

const Tabs = {
    OVERVIEW: Symbol("overview"),
    BUFFERS: Symbol("buffers"),
}
gCurTab = Tabs.OVERVIEW


const SYM_COMMON_PREFIX = "top__DOT__x_soc__DOT__x_cpu_sub_system_axi__DOT__x_rv_integration_platform__DOT__x_cpu_top__DOT__x_ct_top_0__DOT__x_ct_core__DOT__"
function addInsn(insnJson, table) {
    const insnTxt = insnJson.opcode
    if (insnTxt === undefined || insnTxt.length == 0)
        return // Invalid instruction

    const addr = insnJson.addr
    gInsns[addr] = insnJson
    const newRow = document.createElement("tr")

    // Address
    const addrStr = "0x" + insnJson.addr.toString(16)
    const addrCell = document.createElement("td")
    addrCell.textContent = addrStr
    newRow.appendChild(addrCell)

    // Instruction
    const insnCell = document.createElement("td")
    insnCell.textContent = insnJson.opcode
    newRow.appendChild(insnCell)

    table.appendChild(newRow)
    gInsnRows[addr] = newRow
}

function initInsnListings(simTrace) {
    const progCodeTable = document.getElementById("insns-tbody")
    progCodeTable.innerHTML = ""
    gInsnRows = {}
    simTrace.insns.forEach(insn => addInsn(insn, progCodeTable))
}

function initCycleRange(simTrace) {
    const range = document.getElementById("cycle-range")
    range.setAttribute("min", 0)
    range.setAttribute("max", simTrace.cycles.length - 1)

    let startCycle = simTrace.cycles.findIndex(c => c.bufs.rob_pc == FUZZER_CODE_ADDR)
    if (startCycle === -1) {
        startCycle = Math.floor(simTrace.cycles.length / 2)
        alert(`Could not find cycle corresponding to start of fuzzer code, assuming ${startCycle}`)
    }

    const right = document.getElementById("div-line-text-right")
    const pct = (startCycle / getMaxCycle()) * 100

    right.style.left = `${pct}%`
    range.style.setProperty("--range-cutoff", `${pct}%`)

    setCycle(startCycle)
}

function hideTabs() {
    document.getElementById("info-row").classList.add("d-none")
    document.getElementById("buffer-search-row").classList.add("d-none")

    Array.from(document.querySelectorAll("#nav-tabs li a")).forEach(e => e.classList.remove("active"))
}

function switchTabInstructions() {
    hideTabs()
    gCurTab = Tabs.OVERVIEW
    document.getElementById("info-row").classList.remove("d-none")
    document.getElementById("tab-instructions").classList.add("active")
}

function switchTabBufferSearch() {
    hideTabs()
    gCurTab = Tabs.BUFFERS
    document.getElementById("tab-buf-search").classList.add("active")
    document.getElementById("buffer-search-row").classList.remove("d-none")
    updateBufferSearch()
}

function setupViz(simTrace) {
    gSimTrace = simTrace
    initInsnListings(simTrace)
    initCycleRange(simTrace)

    if (simTrace.fullState) {
        document.getElementById("expanding-progress-row").classList.remove("d-none")
        expandStateData(simTrace).then(() => {
            document.getElementById("expanding-progress-row").classList.add("d-none")
            document.getElementById("tab-buf-search").classList.remove("d-none")
            gStateIsExpanded = true
        })
    }

    document.getElementById("upload-msg-row").classList.add("d-none")
    document.getElementById("initial-div-line").classList.add("d-none")
    document.getElementById("cycle-nav-row").classList.remove("d-none")
    document.getElementById("nav-row").classList.remove("d-none")

    switchTabInstructions()
}

function setCycle(i) {
    setSliderVal(i)
    setSliderLabelVal(parseInt(i))
    dispCycle(i)

    if (gCurTab === Tabs.BUFFERS) {
        updateBufferSearch()
        updateDisplayedBuffer()
    }
}

function setCycleNoUpdateBufferSearch(i) {
    setSliderVal(i)
    setSliderLabelVal(parseInt(i))
    dispCycle(i)
}

function getMaxCycle() {
    return parseInt(document.getElementById("cycle-range").max)
}

function getCycle() {
    return parseInt(document.getElementById("cycle-range").value)
}

function setSliderVal(val) {
    document.getElementById("cycle-range").value = val
}

function setSliderLabelVal(val) {
    document.getElementById("cycle-range-label").textContent = "Cycle " + val + "/" + (gSimTrace.cycles.length - 1)
}

function dispFlushSignals(cycle) {
    const flushDiv = document.getElementById("flush-div")
    flushDiv.classList.add("d-none")

    const signalSpan = document.getElementById("flush-signals")
    signalSpan.innerHTML = ""
    gSimTrace.cycles[cycle].flush.forEach(sig => {
        const span = document.createElement("span")
        span.className = "h3"
        span.appendChild(document.createTextNode(sig))
        signalSpan.appendChild(span)
    })

    if (signalSpan.children.length > 0)
        flushDiv.classList.remove("d-none")
}

function dispBuffers(cycle) {
    const tbody = document.getElementById("bufs-tbody")
    tbody.innerHTML = ""

    Object.keys(gSimTrace.cycles[cycle].bufs).forEach(name => {
        const tr = document.createElement("tr")
        const keyCell = document.createElement("td")
        keyCell.classList.add("font-monospace")
        keyCell.textContent = name
        const valCell = document.createElement("td")
        valCell.textContent = gSimTrace.cycles[cycle].bufs[name].toString(16)

        tr.appendChild(keyCell)
        tr.appendChild(valCell)
        tbody.appendChild(tr)
    })
}

function getRobEntryCreationCycle(cycleIndex, robIndex) {
    return gSimTrace.cycles.findLastIndex((data, i) => {
        return i <= cycleIndex && !data.rob[robIndex].vld
    }) + 1;
}

function clearInsnHighlight() {
    let elems = document.querySelectorAll("#insns-tbody tr");
    elems.forEach(el => {
        el.classList.remove("highlight-green");
        el.classList.remove("highlight-red");
    });
}

function setInstructionScroll() {
    const tab = document.getElementById("insns-table")
    const tbody = document.getElementById("insns-tbody")
    const anchor = Array.from(tbody.children).find(c => c.classList.contains("highlight-green"))

    // Leave 3 instructions above for context
    if (anchor)
        tab.scrollTop = anchor.offsetTop - (anchor.clientHeight * 3)
}

function highlightInsnGreen(addr, name) {
    let tr = gInsnRows[addr]
    if (!tr)
        return;
    tr.classList.add("highlight-green")
}

function highlightInsnRed(addr) {
    let tr = gInsnRows[addr]
    if (!tr)
        return;
    tr.classList.add("highlight-red")
}

function dispSq(cycleI) {
    const sqTable = document.querySelector("#store-queue-tbody")
    sqTable.innerHTML = ""

    gSimTrace.cycles[cycleI].sq.forEach(entry => {
        const tr = document.createElement("tr")

        const indexCell = document.createElement("td")
        indexCell.textContent = entry.i.toString()
        tr.appendChild(indexCell)

        const dataCell = document.createElement("td")
        dataCell.textContent = entry.data.toString(16)
        tr.appendChild(dataCell)

        const addr0Cell = document.createElement("td")
        addr0Cell.textContent = entry.addr0.toString(16)
        tr.appendChild(addr0Cell)

        sqTable.appendChild(tr)
    })
}

function dispLq(cycleI) {
    const lqTable = document.querySelector("#load-queue-tbody")
    lqTable.innerHTML = ""

    gSimTrace.cycles[cycleI].lq.forEach(entry => {
        const tr = document.createElement("tr")

        const indexCell = document.createElement("td")
        indexCell.textContent = entry.i.toString()
        tr.appendChild(indexCell)

        const addrCell = document.createElement("td")
        addrCell.textContent = (entry.addr0TTo4 << 4).toString(16)
        tr.appendChild(addrCell)

        const bytesVldCell = document.createElement("td")
        bytesVldCell.textContent = entry.bytesVld.toString(16)
        tr.appendChild(bytesVldCell)

        const secdCell = document.createElement("td")
        secdCell.textContent = entry.secd.toString()
        tr.appendChild(secdCell)

        lqTable.appendChild(tr)
    })
}

function dispLsiq(cycleI) {
    const lsiqTable = document.querySelector("#lsiq-tbody")
    lsiqTable.innerHTML = ""

    gSimTrace.cycles[cycleI].lsiq.forEach(entry => {
        const tr = document.createElement("tr")
        const indexCell = document.createElement("td")
        indexCell.textContent = entry.i.toString()
        tr.appendChild(indexCell)

        const pcCell = document.createElement("td")
        pcCell.classList.add("font-monospace")
        pcCell.textContent = `0x${entry.pc.toString(16)}`
        tr.appendChild(pcCell)

        const dstPregCell = document.createElement("td")
        dstPregCell.textContent = `${entry.dstPreg.toString()}`
        tr.appendChild(dstPregCell)

        const srcPregCell = document.createElement("td")
        srcPregCell.textContent = `${entry.srcPreg.toString()}`
        tr.appendChild(srcPregCell)

        lsiqTable.appendChild(tr)
    })
}

function dispRob(cycleI) {
    clearInsnHighlight()
    const robTable = document.querySelector("#rob tbody")
    robTable.innerHTML = ""

    gSimTrace.cycles[cycleI].rob.forEach(entry => {
        const tr = document.createElement("tr")

        if (entry.isSpec)
            tr.classList.add("table-danger")

        // Rob entry #
        const entryIndexCell = document.createElement("th")
        entryIndexCell.textContent = entry.i.toString()
        tr.appendChild(entryIndexCell)

        // Special case, if there are no instructions listed, we couldn't get
        // any data, and this is bootstrapping code
        if (entry.insns.length == 0) {
            const td = document.createElement("td")
            td.setAttribute("colspan", "5")
            td.textContent = "(bootstrap code)"
            td.classList.add("text-center")
            tr.appendChild(td)
            robTable.appendChild(tr)
            return
        }

        // ROB Entry start address
        const addrCell = document.createElement("td")
        addrCell.classList.add("font-monospace")
        addrCell.textContent = `0x${Math.min(...entry.insns).toString(16)}`
        tr.appendChild(addrCell)

        // Instructions
        const insnCell = document.createElement("td")
        insnCell.innerHTML = entry.insns.map(a => gInsns[a].opcode).join("<br/>")
        insnCell.classList.add("font-monospace")
        tr.appendChild(insnCell)

        entry.insns.forEach(a => {
            if (entry.isSpec)
                highlightInsnRed(a)
            else
                highlightInsnGreen(a)
        })

        // Flags
        const flagsCell = document.createElement("td")
        let flags = []
        Object.keys(entry.flags).forEach(flag => {
            if (entry.flags[flag])
                flags.push(flag.toString())
        })
        flagsCell.textContent = flags.join(",")
        tr.appendChild(flagsCell)

        // Num complete
        const numCompleteCell = document.createElement("td")
        numCompleteCell.textContent = `${entry.numRem} / ${entry.insns.length}`
        tr.appendChild(numCompleteCell)

        // Complete
        const cmpltCell = document.createElement("td")
        const check = document.createElement("i")
        check.className = "bi bi-check-lg h4"
        if (!entry.cmplt)
            check.classList.add("invisible")

        cmpltCell.appendChild(check)

        tr.appendChild(cmpltCell)

        // Add new row
        robTable.appendChild(tr)
    })
}

function processCycleData(simTrace) {
    // Find every cycle in which a branch entry comes into existence
    // in the BJU.
    const brCreateCycles = simTrace.cycles.flatMap((cycleData, i) => {
        const prevCycle = simTrace.cycles[i - 1]
        if (!prevCycle)
            return []; // cycle 0

        const lastBr = cycleData.rob.findLastIndex(v => v.vld && v.bju)
        if (lastBr == -1 || prevCycle.rob[lastBr].vld)
            return [] // Not the exact cycle this branch occurs

        return i;
    })


    brCreationCycles.forEach(cycleI => {
        const taken = simTrace.cycles.internalBuffers.back_cond_taken
        let currCycle = cycleI
        while (true) {
            simTrace.cycles[currCycle]
        }
    })
}

function dispRegisters(i) {
    const regDiv = document.getElementById("registers")
    regDiv.innerHTML = ""

    const regVals = gSimTrace.cycles[i].prf.vals
    const regTaints = gSimTrace.cycles[i].prf.taints
    const rowSize = 4;
    for (let rowStart = 0; rowStart < regVals.length; rowStart += rowSize) {
        const chunk = regVals.slice(rowStart, rowStart + rowSize);
        const regElems = chunk.map((regVal, rowI) => {
            const ret = document.createElement("span")

            // \xa0 == Non-breaking space for proper alignment
            const regI = rowStart + rowI
            const indexStr = regI.toString().padStart(2, "\xa0")
            ret.appendChild(document.createTextNode(`${indexStr} = `))

            const regStr = regVal.toString(16).padStart(16, "0") + "\xa0"
            const regNode = document.createElement("span")
            regNode.textContent = regStr

            // Highlight tainted regs red, non-zero values green
            if (regTaints[regI])
                regNode.classList.add("highlight-red")
            else if (regVal !== 0)
                regNode.classList.add("highlight-green")

            ret.appendChild(regNode)

            return ret
        })

        const p = document.createElement("p")
        regElems.forEach(e => p.appendChild(e))
        regDiv.appendChild(p)
    }
}

// Compares two arrays without respect to their order
function arraysEqOrdered(a, b) {
    if (a === b) return true
    if (a === null || b === null) return false
    if (a.length !== b.length) return false

    // Shallow copy, this will break callers if there are objects in the array
    const a_cpy = a.slice()
    const b_cpy = b.slice()
    a_cpy.sort()
    b_cpy.sort()
    for (let i = 0; i < a_cpy.length; i++) {
        if (a_cpy[i] !== b_cpy[i])
            return false
    }

    return true
}

function hasSpecWin(c) {
    // Any state in which an incomplete branch is followed by
    // a valid entry contains a speculation window
    const branchI = c.rob.findIndex(e => e.flags.bju && !e.cmplt)
    if (branchI === -1)
        return false

    // If this incomplete branch is followed by anything at
    // all => speculation
    return branchI !== c.rob.length - 1
}

function gotoNextSpecWin() {
    // Advance past the current speculative window, if it exists
    let cyc = gSimTrace.cycles.findIndex((c, i) => i >= getCycle() && !hasSpecWin(c))
    cyc = gSimTrace.cycles.findIndex((c, i) => i > cyc && hasSpecWin(c))
    if (cyc !== -1)
        setCycle(cyc)
}

function gotoPrevSpecWin() {
    // Advance just before the current speculative window, if it exists
    let cyc = gSimTrace.cycles.findLastIndex((c, i) => i <= getCycle() && !hasSpecWin(c))

    // Backup to the end of the previous spec window, if it exists
    cyc = gSimTrace.cycles.findLastIndex((c, i) => i < cyc && hasSpecWin(c))
    if (cyc != -1) {
        // We're now at the end of the previous speculative window
        // Backup to the start of it
        cyc = gSimTrace.cycles.findLastIndex((c, i) => i < cyc && !hasSpecWin(c)) + 1
        if (cyc !== -1)
            setCycle(cyc)
    }
}

function gotoNextPrfUpdate() {
    const cur = JSON.stringify(gSimTrace.cycles[getCycle()].prf.vals)
    const cyc = gSimTrace.cycles.findIndex((c, i) => i > getCycle() && JSON.stringify(c.prf.vals) !== cur)
    if (cyc !== -1)
        setCycle(cyc)
}

function gotoPrevPrfUpdate() {
    const cur = JSON.stringify(gSimTrace.cycles[getCycle()].prf.vals)
    const cyc = gSimTrace.cycles.findLastIndex((c, i) => i < getCycle() && JSON.stringify(c.prf.vals) !== cur)
    if (cyc !== -1)
        setCycle(cyc)
}

function gotoNextPrfTaint() {
    const cur = JSON.stringify(gSimTrace.cycles[getCycle()].prf.taints)
    const cyc = gSimTrace.cycles.findIndex((c, i) => i > getCycle() && JSON.stringify(c.prf.taints) !== cur)
    if (cyc !== -1)
        setCycle(cyc)
}

function gotoPrevPrfTaint() {
    const cur = JSON.stringify(gSimTrace.cycles[getCycle()].prf.taints)
    const cyc = gSimTrace.cycles.findLastIndex((c, i) => i < getCycle() && JSON.stringify(c.prf.taints) !== cur)
    if (cyc !== -1)
        setCycle(cyc)
}

function gotoNextInst() {
    let curCyc = getCycle()
    const curRetiring = gSimTrace.cycles[curCyc].retiring
    const newCyc = gSimTrace.cycles.findIndex((cyc, i) => {
        // Next cycle where _anything_ is retiring and the retire pad state
        // does not equal the current retire pad state
        const newRetiring = cyc.retiring
        return i > curCyc && newRetiring.length !== 0 && !arraysEqOrdered(curRetiring, newRetiring)
    })

    if (newCyc !== -1)
        setCycle(newCyc)
}

function gotoPrevInst() {
    let curCyc = getCycle();
    const curRetiring = gSimTrace.cycles[curCyc].retiring
    const newCyc = gSimTrace.cycles.findLastIndex((cyc, i) => {
        // First preceeding cycle where _anything_ is retiring and the retire
        // pad state does not equal the current retire pad state
        const newRetiring = cyc.retiring
        return i < curCyc && newRetiring.length !== 0 && !arraysEqOrdered(curRetiring, newRetiring)
    }) - 1

    if (newCyc !== -1)
        setCycle(newCyc)
}

function gotoPrevRobUpdate() {
    const curCyc = getCycle()
    const curRob = JSON.stringify(gSimTrace.cycles[curCyc].rob)
    const newCyc = gSimTrace.cycles.findLastIndex((cyc, i) => {
        return i < curCyc && JSON.stringify(cyc.rob) !== curRob
    })

    if (newCyc !== -1)
        setCycle(newCyc)
}

function gotoNextRobUpdate() {
    const curCyc = getCycle()
    const curRob = JSON.stringify(gSimTrace.cycles[curCyc].rob)
    const newCyc = gSimTrace.cycles.findIndex((cyc, i) => {
        return i > curCyc && JSON.stringify(cyc.rob) !== curRob
    })

    if (newCyc !== -1)
        setCycle(newCyc)
}

function gotoPrevFlush() {
    let curCyc = getCycle();

    // If a flush signal is currently active, skip before it
    curCyc = gSimTrace.cycles.findLastIndex((cyc, i) => {
        return i <= curCyc && cyc.flush.length === 0
    })

    const newCyc = gSimTrace.cycles.findLastIndex((cyc, i) => {
        return i < curCyc && cyc.flush.length !== 0
    })

    if (newCyc !== -1)
        setCycle(newCyc)
}

function gotoNextFlush() {
    let curCyc = getCycle();

    // If a flush signal is currently active, skip past it
    curCyc = gSimTrace.cycles.findIndex((cyc, i) => {
        return i >= curCyc && cyc.flush.length === 0
    })

    if (curCyc === -1)
        return // We're at the very end and there's a flush signal active

    const newCyc = gSimTrace.cycles.findIndex((cyc, i) => {
        return i > curCyc && cyc.flush.length !== 0
    })

    if (newCyc !== -1)
        setCycle(newCyc)
}

function dispRetired(cycleI) {
    const insns = calcRetired(cycleI, 5)
    const retireTable = document.getElementById("retire-tbody")
    retireTable.innerHTML = ""
    insns.forEach(insn => {
        const tr = document.createElement("tr")
        const addrTd = document.createElement("td")
        addrTd.classList.add("font-monospace")
        addrTd.textContent = `0x${insn.addr.toString(16)}`
        tr.appendChild(addrTd)

        const instTd = document.createElement("td")
        instTd.classList.add("font-monospace")
        if (insn.addr < 0x1000)
            instTd.textContent = "(boot code)"
        else
            instTd.textContent = gInsns[insn.addr] ? gInsns[insn.addr].opcode : "???"
        tr.appendChild(instTd)

        const ageTd = document.createElement("td")
        ageTd.textContent = `${insn.age}`
        tr.appendChild(ageTd)

        retireTable.appendChild(tr)
    })
}

// Returns the last n retired instructions at cycle cycleI
function calcRetired(cycleI, n) {
    let insns = []
    for (let i = cycleI; i > 0; i--) {
        if (insns.length >= 5)
            break
        const curRetiring = gSimTrace.cycles[i].retiring
        if (curRetiring.length == 0)
            continue

        // Find the point in time at which this instruction was first shown as
        // retired In other words, only add to insns when, on the preceeding
        // cycle, the instruction was not retired.
        curRetiring.filter(insn => {
            return gSimTrace.cycles[i-1].retiring.find(prevInsn => prevInsn == insn) === undefined
        }).forEach(v => {
            insns.push({
                addr: v,
                age: cycleI - i
            })
        })
    }

    return insns;
}

function b64ToNumeric(s) {
    return Array.from(atob(s))
        .reduce((a, v, i) => a + (v.charCodeAt(0) * Math.pow(256, i)), 0)
}

function b64ToString(s, base) {
    return b64ToNumeric(s).toString(base)
}

function b64ToBufLen(s) {
    // Base64 encodes 6 bits per char, padded with ='s to be a multiple of 8 bits
    // The length of the underlying buffer is the length of the b64 string * (3/4)
    // minus one byte for each ='s on the end (up to 2)
    let bufLen = ((s.length / 4) * 3)
    if (s[s.length - 1] == "=")
        bufLen--
    if (s[s.length - 2] == "=")
        bufLen--
    return bufLen
}

function bufIsTainted(sym, cycle) {
    return Array.from(atob(getBufTaint(sym, cycle))).some(e => e !== "\0")
}

function getBufTaint(sym, cycle) {
    const i = cycle - gSimTrace.fullState.startCycle
    return gExpandedState.taints[i][gSimTrace.fullState.ids[sym]]
}

function getBufVal(sym, cycle) {
    const i = cycle - gSimTrace.fullState.startCycle
    return gExpandedState.vals[i][gSimTrace.fullState.ids[sym]]
}

function getMostCommonBufVals(sym, n) {
    // Returns an array of size n of format [ [value_in_b64, num_occurrences],...]
    let valsMap = new Map()
    for (let cyc = gSimTrace.fullState.startCycle; cyc < getMaxCycle(); cyc++) {
        const cycVal = getBufVal(sym, cyc)
        valsMap.set(cycVal, valsMap.has(cycVal) ? valsMap.get(cycVal) + 1 : 1)
    }

    const ret = []
    const valsSorted = new Map([...valsMap.entries()].sort((a, b) => b[1] - a[1])).entries()
    for (let i = 0; i < n; i++) {
        const iter = valsSorted.next()
        if (iter.done)
            break
        ret.push([b64ToNumeric(iter.value[0]), iter.value[1]])
    }

    return ret
}

function displayBuffer(sym) {
    gDisplayedBuffer = sym
    updateDisplayedBuffer()
}

function updateDisplayedBuffer() {
    if (!gDisplayedBuffer)
        return

    if (getCycle() < gSimTrace.fullState.startCycle) {
        // Current cycle preceeds us having buffer data
        document.getElementById("buf-details-placeholder").classList.add("d-none")
        document.getElementById("buf-info-div").classList.add("d-none")
        return
    } else {
        document.getElementById("buf-details-placeholder").classList.remove("d-none")
        document.getElementById("buf-info-div").classList.add("d-none")
    }

    const val = getBufVal(gDisplayedBuffer, getCycle())
    const bufLen = b64ToBufLen(val)
    const taint = getBufTaint(gDisplayedBuffer, getCycle())

    // Find next taint and value change
    let nextTaint, nextTaintChange, nextVal, nextValChange
    for (let i = getCycle() + 1; i < getMaxCycle() && (!nextTaint || !nextVal); i++) {
        if (!nextTaint && getBufTaint(gDisplayedBuffer, i) !== taint) {
            nextTaintChange = i;
            nextTaint = "0x" + b64ToString(getBufTaint(gDisplayedBuffer, i), 16).padStart(bufLen * 2, "0")
        }

        if (!nextVal && getBufVal(gDisplayedBuffer, i) !== val) {
            nextValChange = i;
            nextVal = "0x" + b64ToString(getBufVal(gDisplayedBuffer, i), 16).toString(16)
        }
    }

    const symParts = gDisplayedBuffer.split("__DOT__")
    document.getElementById("buf-title").textContent = symParts[symParts.length-1]
    document.getElementById("buf-info-location").innerHTML =
        symParts.join('<br/><i class="bi bi-arrow-right ms-4 me-2"></i>')
    document.getElementById("buf-info-taint").innerHTML = bufIsTainted(gDisplayedBuffer, getCycle()) ?
        `<span class="font-monospace">0x${b64ToString(taint, 16).padStart(bufLen * 2, "0")}</span>` :
        "not tainted"
    const arrowRight = '<i class="bi bi-arrow-right mx-1"></i>'
    document.getElementById("buf-info-next-taint").innerHTML = nextTaint ?
        `Cycle ${nextTaintChange} ${arrowRight} <span class="font-monospace">${nextTaint}</span>` :
        "no changes from this cycle onwards"
    document.getElementById("buf-info-next-val").innerHTML = nextVal ?
        `Cycle ${nextValChange} ${arrowRight} <span class="font-monospace">${nextVal}</span>` :
        "no changes from this cycle onwards"

    const mostCommon = getMostCommonBufVals(gDisplayedBuffer, 16)
    document.getElementById("buf-info-common-vals").innerHTML =
        mostCommon.map(v => `<span class="font-monospace">0x${v[0].toString(16)}</span> (${v[1]})`).join(", ")
    document.getElementById("buf-info-common-vals-ls").innerHTML =
        mostCommon.map(v => `<span class="font-monospace">0x${(v[0] << 1).toString(16)}</span> (${v[1]})`).join(", ")

    document.getElementById("buf-info-value-hex").textContent = b64ToString(val, 16)
    document.getElementById("buf-info-value-dec").textContent = b64ToString(val, 10)
    document.getElementById("buf-info-value-bin").textContent = b64ToString(val, 2)
    document.getElementById("buf-info-cpp-sym").innerHTML = `sim->top->rootp-><br/>${gDisplayedBuffer}`

    // Hide placeholder and show table if not done already
    document.getElementById("buf-details-placeholder").classList.add("d-none")
    document.getElementById("buf-info-div").classList.remove("d-none")
}

function updateBufferSearch() {
    if (!gStateIsExpanded)
        return // Only usable when we have a fully-expanded state

    if (getCycle() < gSimTrace.fullState.startCycle) {
        // Current cycle preceeds us having buffer data
        document.getElementById("buf-search-results-unavailable").classList.remove("d-none")
        document.getElementById("buf-search-results").classList.add("d-none")
        return
    } else {
        document.getElementById("buf-search-results-unavailable").classList.add("d-none")
        document.getElementById("buf-search-results").classList.remove("d-none")
    }

    // Search parameters
    let nameQuery = document.getElementById("buf-name-input").value
    let valueQuery = document.getElementById("buf-value-input").value

    const tbody = document.querySelector("#buf-results-table tbody")
    nameQuery = nameQuery.replaceAll(".", "__DOT__")
    const valueQueryNumeric = parseInt(valueQuery, 16)
    const taintedOnly = document.getElementById("tainted-only-check").checked
    const rightShiftOne = document.getElementById("right-shift-one-check").checked
    const omitBools = document.getElementById("omit-bools-check").checked

    tbody.innerHTML = ""
    const syms = Object.keys(gSimTrace.fullState.ids)
        .filter(v => nameQuery.length !== 0 ? v.includes(nameQuery) : true)
        .filter(v => {
            const valB64 = getBufVal(v, getCycle())
            const val = b64ToNumeric(valB64)
            if (omitBools && ((val === 0 || val === 1) && b64ToBufLen(valB64) === 1))
                return false

            if (valueQuery.length === 0)
                return true

            return val === valueQueryNumeric || (rightShiftOne && (val == (valueQueryNumeric >> 1)))
        })
        .filter(v => taintedOnly ? bufIsTainted(v, getCycle()) : true)

    const maxSyms = 500
    document.getElementById("buf-search-results-number").textContent =
        syms.length > maxSyms ? `List capped at ${maxSyms} results` : `${syms.length} results`

    syms.slice(0, maxSyms).forEach(v => {
            const tr = document.createElement("tr")
            const symParts = v.replace(SYM_COMMON_PREFIX, "").split("__DOT__")

            // Module Name
            const modCell = document.createElement("td")
            modCell.style["font-size"] = "0.7rem"
            modCell.className = "font-monospace"
            const modCellText = symParts.slice(0, symParts.length-1).join('<br/><i class="bi bi-arrow-right mx-1"></i>')
            modCell.innerHTML = modCellText == "" ? "(top level)" : modCellText
            tr.appendChild(modCell)

            // Buffer name
            const nameCell = document.createElement("td")
            nameCell.className = "text-break font-monospace"
            nameCell.textContent = symParts[symParts.length-1]
            tr.appendChild(nameCell)

            // Buffer value
            const val = getBufVal(v, getCycle())
            const valueCell = document.createElement("td")
            valueCell.textContent = `0x${b64ToString(val, 16)}`
            if (b64ToNumeric(val) === 0)
                valueCell.classList.add("text-muted")

            // Yes, this should be done with CSS, but it's a total pain
            // text-overflow: ellipsis doesn't work with tables unless they
            // have table-layout: fixed, and that breaks a bunch of stuff
            if (valueCell.textContent.length > 16)
                valueCell.textContent = `${valueCell.textContent.slice(0, 16)}...`
            tr.appendChild(valueCell)

            // Buffer Tainted
            const taintedCell = document.createElement("td")
            const taintedIcon = document.createElement("i")
            taintedIcon.classList = "bi bi-exclamation-octagon-fill h4"
            if (!bufIsTainted(v, getCycle()))
                taintedIcon.classList.add("invisible")
            taintedCell.appendChild(taintedIcon)
            tr.appendChild(taintedCell)

            // Buffer size
            const nBytesCell = document.createElement("td")
            nBytesCell.textContent = b64ToBufLen(val).toString()

            tr.appendChild(nBytesCell)

            tbody.appendChild(tr)
            tr.addEventListener("click", (sym => {
                return e => displayBuffer(sym)
            })(v))
        })
}

function dispCycle(i) {
    dispBuffers(i)
    dispFlushSignals(i)
    dispRob(i)
    dispLsiq(i)
    dispLq(i)
    dispSq(i)
    dispRegisters(i)
    dispRetired(i)
    setInstructionScroll()
}

function delay(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

function updateProgressSlider(pct) {
    const bar = document.getElementById("bufs-progress")
    bar.style.width = `${pct}%`
    bar.innerHTML = `${Math.round(pct)}%`

    const texts = [
        "Reticulating splines",
        "Solving softsec challenges",
        "Pulling an AOS all-nighter",
        "Brainstorming amusing loading messages",
        "Training branch predictors",
        "Flushing caches",
        "Reloading caches",
        "Dumping firmware",
        "Propagating taint",
        "Decoding instructions",
        "Retiring instructions",
        "Adding NSA backdoors",
        "Patching microcode",
        "Calculating transistor budget",
        "Breaking Moore's law",
        "Sending phishing emails",
        "Injecting faults",
        "Correlating power traces",
        "Desoldering capacitors",
        "Gauging vibes",
        "Selling $INTC",
        "Buying $NVDA",
        "Breaking prod",
        "Acquiring VC funding",
    ]
    const taskText = document.getElementById("expanding-task-text")
    let lastUpdate = taskText.dataset.lastUpdate ? parseInt(taskText.dataset.lastUpdate) : undefined
    if (lastUpdate === undefined || lastUpdate === 30) {
        taskText.textContent = texts[Math.floor(Math.random() * texts.length)]
        lastUpdate = 0
    }
    taskText.dataset.lastUpdate = lastUpdate + 1
}

async function expandInput(input, output, tot, processed) {
    let curState = input[0] // element 0 always has the full set
    output.push(structuredClone(curState))
    for (let i = 1; i < input.length; i++) {
        // Experimentally-determined good tradeoff between UI responsiveness
        // and speed
        if (i % 40 == 0) {
            updateProgressSlider((processed / tot) * 100)
            await delay(50)
        }

        // Update curState to reflect all changes this cycle
        Object.keys(input[i]).forEach(id => {
            curState[id] = input[i][id]
        })

        output.push(Object.assign({}, curState))
        processed++
    }
}

async function expandStateData(simTrace) {
    updateProgressSlider(0)
    const tot = simTrace.fullState.vals.length + simTrace.fullState.taints.length
    return expandInput(simTrace.fullState.vals, gExpandedState.vals, tot, 0).then(() => {
        return expandInput(simTrace.fullState.taints, gExpandedState.taints, tot, simTrace.fullState.vals.length)
    })
}

document.getElementById("trace-file-upload").addEventListener("change", function(event) {
    const file = event.target.files[0]
    if (!file || file.type !== "application/json") {
        alert("File is not valid JSON")
        return
    }

    const reader = new FileReader()
    reader.onload = function(e) {
        try {
            const simTrace = JSON.parse(e.target.result)
            setupViz(simTrace)
            document.title = `${file.name} - OpenC910 Viz`
        } catch (error) {
            throw error
            alert(error)
        }
    }
    reader.readAsText(file)
})

const cycleChangeVals = [1, 10, 20]
cycleChangeVals.forEach(val => {
    const funcGen = function(val) {
        return () => {
            // Clamp to range of allowable cycles
            setCycle(Math.max(Math.min(getCycle() + val, getMaxCycle()), 0))
        }
    }

    document.getElementById("cycle-plus-" + val).addEventListener("click", funcGen(val))
    document.getElementById("cycle-minus-" + val).addEventListener("click", funcGen(-val))
})

document.getElementById("goto-next-flush").addEventListener("click", gotoNextFlush)
document.getElementById("goto-next-rob-update").addEventListener("click", gotoNextRobUpdate)
document.getElementById("goto-next-inst").addEventListener("click", gotoNextInst)
document.getElementById("goto-next-spec-win").addEventListener("click", gotoNextSpecWin)
document.getElementById("goto-next-prf-update").addEventListener("click", gotoNextPrfUpdate)
document.getElementById("goto-next-prf-taint").addEventListener("click", gotoNextPrfTaint)

document.getElementById("goto-prev-flush").addEventListener("click", gotoPrevFlush)
document.getElementById("goto-prev-rob-update").addEventListener("click", gotoPrevRobUpdate)
document.getElementById("goto-prev-inst").addEventListener("click", gotoPrevInst)
document.getElementById("goto-prev-spec-win").addEventListener("click", gotoPrevSpecWin)
document.getElementById("goto-prev-prf-update").addEventListener("click", gotoPrevPrfUpdate)
document.getElementById("goto-prev-prf-taint").addEventListener("click", gotoPrevPrfTaint)

// We want to avoid calling updateBufferSearch if unnecessary as it is a very
// heavyweight operation. We only call updateBufferSearch on mouseup on the
// slider. Calling it on every slider change noticably slows down the browser.
document.getElementById("cycle-range").addEventListener("input", e => setCycleNoUpdateBufferSearch(getCycle()))
document.getElementById("cycle-range").addEventListener("mouseup", e => setCycle(getCycle()))

// Debounce all the buffer search text inputs to prevent excessive invocations
// of updateBufferSearch
function debounce(callback, delay) {
  let timer
  return function() {
    clearTimeout(timer)
    timer = setTimeout(() => {
      callback();
    }, delay)
  }
}
document.getElementById("buf-name-input").addEventListener("input", debounce(updateBufferSearch, 150))
document.getElementById("buf-value-input").addEventListener("input", debounce(updateBufferSearch, 150))
document.getElementById("tainted-only-check").addEventListener("change", updateBufferSearch)
document.getElementById("right-shift-one-check").addEventListener("change", updateBufferSearch)
document.getElementById("omit-bools-check").addEventListener("change", updateBufferSearch)

// Dark/light mode
function setDarkMode() {
    document.querySelector("html").setAttribute("data-bs-theme", "dark")
}

function setLightMode() {
    document.querySelector("html").setAttribute("data-bs-theme", "light")
}

document.getElementById("dropdown-light").addEventListener("click", setLightMode)
document.getElementById("dropdown-dark").addEventListener("click", setDarkMode)
window.onload = function() {
    document.getElementById("trace-file-upload").value = "";
    document.getElementById("buf-name-input").value = "";
    document.getElementById("buf-value-input").value = "";
    document.getElementById("tainted-only-check").checked = false
    document.getElementById("right-shift-one-check").checked = false
    document.getElementById("omit-bools-check").checked = false

    if (window.matchMedia('(prefers-color-scheme: dark)').matches)
        setDarkMode()
    else
        setLightMode()
}

document.getElementById("tab-instructions").addEventListener("click", switchTabInstructions)
document.getElementById("tab-buf-search").addEventListener("click", switchTabBufferSearch)

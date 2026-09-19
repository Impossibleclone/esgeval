// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Test, stdError} from "forge-std/Test.sol";
import {ESGRegistry} from "../src/ESGRegistry.sol";

contract ESGRegistryTest is Test {
    ESGRegistry registry;
    address owner = address(0xA11CE);
    address auditor = address(0xB0B);

    function setUp() public {
        vm.prank(owner);
        registry = new ESGRegistry();
    }

    function test_LogReportStoresRecord() public {
        address random = address(0x1234);
        vm.prank(random);
        // only owner may commit
        vm.expectRevert("ESGRegistry: caller is not the owner");
        registry.logReport("AAPL", 85, "QmTest123", auditor, "0xsig");

        vm.prank(owner);
        registry.logReport("AAPL", 85, "QmTest123", auditor, "0xsig");

        assertEq(registry.reportCount("AAPL"), 1);
        ESGRegistry.Report[] memory history = registry.getCompanyHistory("AAPL");
        assertEq(history.length, 1);
        assertEq(history[0].score, 85);
        assertEq(history[0].ipfsCid, "QmTest123");
        assertEq(history[0].auditor, auditor);
        assertEq(history[0].companyId, "AAPL");
        assertEq(history[0].timestamp, block.timestamp);
    }

    function test_ScoreRangeEnforced() public {
        vm.prank(owner);
        vm.expectRevert("ESGRegistry: score out of range");
        registry.logReport("TSLA", 101, "QmX", auditor, "0xsig");
    }

    function test_CidCannotBeReused() public {
        vm.prank(owner);
        registry.logReport("AAPL", 80, "QmUnique", auditor, "0xsig");
        vm.prank(owner);
        vm.expectRevert("ESGRegistry: CID already logged");
        registry.logReport("MSFT", 90, "QmUnique", auditor, "0xsig");
    }

    function test_EmptyCidRejected() public {
        vm.prank(owner);
        vm.expectRevert("ESGRegistry: empty CID");
        registry.logReport("AAPL", 80, "", auditor, "0xsig");
    }

    function test_HistoryIsImmutableAppendOnly() public {
        vm.prank(owner);
        registry.logReport("AAPL", 70, "QmA", auditor, "0xsig");
        vm.prank(owner);
        registry.logReport("AAPL", 80, "QmB", auditor, "0xsig");
        ESGRegistry.Report[] memory history = registry.getCompanyHistory("AAPL");
        assertEq(history.length, 2);
        assertEq(history[0].score, 70);
        assertEq(history[1].score, 80);
    }
}
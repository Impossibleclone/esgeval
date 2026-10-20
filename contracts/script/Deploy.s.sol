// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Script, console} from "forge-std/Script.sol";
import {ESGRegistry} from "../src/ESGRegistry.sol";

/// @notice Deploy the ESGRegistry to the Polygon Amoy testnet.
/// @dev Usage: PRIVATE_KEY=<deployer key> forge script script/Deploy.s.sol:DeployESGRegistry \
///            --rpc-url $ALCHEMY_RPC_URL --broadcast
///
/// The deployed address is printed to stdout ("ESGRegistry deployed at: 0x…")
/// and picked up by scripts/deploy_contract.sh, which writes it into
/// backend/.env as CONTRACT_ADDRESS. (Foundry 1.x forbids vm.writeFile
/// without an explicit fs_permission, so the shell script handles it.)
contract DeployESGRegistry is Script {
    function run() external {
        uint256 deployerKey = vm.envUint("PRIVATE_KEY");
        address deployer = vm.addr(deployerKey);
        console.log("Deployer:", deployer);

        vm.startBroadcast(deployerKey);
        ESGRegistry registry = new ESGRegistry();
        vm.stopBroadcast();

        console.log("ESGRegistry deployed at:", address(registry));
    }
}

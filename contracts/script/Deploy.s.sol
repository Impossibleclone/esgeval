// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Script, console} from "forge-std/Script.sol";
import {ESGRegistry} from "../src/ESGRegistry.sol";

/// @notice Deploy the ESGRegistry to the Polygon Amoy testnet.
/// @dev Usage: PRIVATE_KEY=<deployer key> ALCHEMY_RPC_URL=<alchemy amoy rpc> \
///            forge script script/Deploy.s.sol:DeployESGRegistry \
///            --rpc-url $ALCHEMY_RPC_URL --broadcast --verify
contract DeployESGRegistry is Script {
    function run() external {
        uint256 deployerKey = vm.envUint("PRIVATE_KEY");
        address deployer = vm.addr(deployerKey);
        console.log("Deployer:", deployer);

        vm.startBroadcast(deployerKey);
        ESGRegistry registry = new ESGRegistry();
        vm.stopBroadcast();

        console.log("ESGRegistry deployed at:", address(registry));

        // Copy this address into backend/.env as CONTRACT_ADDRESS
        vm.writeFile("deploy-address.txt", vm.toString(address(registry)));
    }
}
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title ESGRegistry
 * @notice Immutable logging of verified ESG reports for transparency.
 *
 * The FastAPI backend acts as the oracle: after a Human Auditor cryptographically
 * signs a provisional score with MetaMask, the backend routes a transaction
 * through Alchemy which calls `logReport`. The final verified score, the IPFS
 * CID of the original PDF, and the auditor's wallet address are etched onto the
 * Polygon (Amoy testnet) chain and can never be altered.
 */
contract ESGRegistry {
    struct Report {
        string companyId;
        uint8 score;          // final verified score, 0-100
        string ipfsCid;       // CID of the pinned original PDF
        address auditor;      // wallet address that cryptographically approved
        uint256 timestamp;    // block timestamp at commit time
        string signature;     // EIP-191 signature of the auditor (for future
                              // on-chain verification)
    }

    address public owner;

    mapping(string => Report[]) public companyReports;
    // Deduplicate: one CID can only ever be logged once.
    mapping(bytes32 => bool) public reportLogged;

    event ReportLogged(
        string indexed companyId,
        uint8 score,
        string ipfsCid,
        address indexed auditor,
        uint256 timestamp
    );

    modifier onlyOwner() {
        require(msg.sender == owner, "ESGRegistry: caller is not the owner");
        _;
    }

    constructor() {
        owner = msg.sender;
    }

    /**
     * @notice Commit a verified ESG report to the chain.
     * @dev    Only the owner (the backend/oracle wallet) may commit.
     * @param companyId   Company identifier, e.g. ticker "AAPL"
     * @param score       Final verified score, 0-100
     * @param ipfsCid     IPFS CID of the audited PDF
     * @param auditor     Wallet address of the human auditor that signed the payload
     * @param signature   EIP-191 signature hex provided by the auditor
     */
    function logReport(
        string calldata companyId,
        uint8 score,
        string calldata ipfsCid,
        address auditor,
        string calldata signature
    ) external onlyOwner {
        require(score <= 100, "ESGRegistry: score out of range");
        require(bytes(ipfsCid).length > 0, "ESGRegistry: empty CID");

        bytes32 key = keccak256(abi.encodePacked(ipfsCid));
        require(!reportLogged[key], "ESGRegistry: CID already logged");

        reportLogged[key] = true;
        companyReports[companyId].push(
            Report({
                companyId: companyId,
                score: score,
                ipfsCid: ipfsCid,
                auditor: auditor,
                timestamp: block.timestamp,
                signature: signature
            })
        );

        emit ReportLogged(companyId, score, ipfsCid, auditor, block.timestamp);
    }

    /**
     * @notice Read the full immutable history of a company's verified reports.
     */
    function getCompanyHistory(string calldata companyId)
        external
        view
        returns (Report[] memory)
    {
        return companyReports[companyId];
    }

    /**
     * @notice Number of on-chain reports recorded for a company.
     */
    function reportCount(string calldata companyId) external view returns (uint256) {
        return companyReports[companyId].length;
    }
}